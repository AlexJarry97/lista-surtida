"use strict";

const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const cdk = require("aws-cdk-lib");
const { aws_apigatewayv2: api, aws_lambda: lambda, aws_iam: iam, aws_dynamodb: db } = cdk;

const args = process.argv.slice(2);
if (args.length && (args.length !== 1 || args[0] !== "--operador")) {
  throw new Error("Uso: node infra.cjs [--operador]");
}
const active = args.length === 1;
const name = "ListaSurtidaCajaEjemplo";
const deadline = active ? Math.floor(Date.now() / 1000) + 3600 : 0;
const outdir = process.env.CDK_OUTDIR || fs.mkdtempSync(path.join(os.tmpdir(), "caja-cdk-"));
const app = new cdk.App({outdir, analyticsReporting: false, autoSynth: false});
const stack = new cdk.Stack(app, name, {
  synthesizer: new cdk.BootstraplessSynthesizer(),
  env: {region: "us-east-2"},
  description: active ? "Caja presencial de prueba con cierre absoluto" : "Caja presencial cerrada",
});
const {ACCOUNT_ID: account, REGION: region, PARTITION: partition} = cdk.Aws;
const operator = active ? new cdk.CfnParameter(stack, "OperadorArn", {
  type: "String", noEcho: true, maxLength: 640,
  allowedPattern: "arn:aws:(iam::[0-9]{12}:user/([A-Za-z0-9_+=,.@-]+/)*[A-Za-z0-9_+=,.@-]{1,64}|sts::[0-9]{12}:assumed-role/[A-Za-z0-9_+=,.@-]{1,64}/[A-Za-z0-9_+=,.@-]{2,64})",
}).valueAsString : "";

const parameter = "/ejemplo/lista-surtida/pey";
const table = new db.CfnTable(stack, "Reserva", {
  tableName: name,
  billingMode: "PAY_PER_REQUEST",
  attributeDefinitions: [{attributeName: "pk", attributeType: "S"}],
  keySchema: [{attributeName: "pk", keyType: "HASH"}],
  deletionProtectionEnabled: true,
});
table.applyRemovalPolicy(cdk.RemovalPolicy.RETAIN, {applyToUpdateReplacePolicy: true});
const role = new iam.CfnRole(stack, "Ejecucion", {
  assumeRolePolicyDocument: {
    Version: "2012-10-17",
    Statement: [{Effect: "Allow", Principal: {Service: "lambda.amazonaws.com"}, Action: "sts:AssumeRole"}],
  },
  policies: active ? [{
    policyName: "SoloCajaPresencial",
    policyDocument: {
      Version: "2012-10-17",
      Statement: [
        {
          Effect: "Allow", Action: ["dynamodb:GetItem", "dynamodb:PutItem"], Resource: table.attrArn,
          Condition: {
            "ForAllValues:StringEquals": {"dynamodb:LeadingKeys": ["caja#ejemplo"]},
            Null: {"dynamodb:LeadingKeys": "false"},
          },
        },
        {
          Effect: "Allow", Action: "ssm:GetParameter",
          Resource: `arn:${partition}:ssm:${region}:${account}:parameter${parameter}`,
        },
      ],
    },
  }] : undefined,
});

const gateway = new api.CfnApi(stack, "CajaApi", {
  name, protocolType: "HTTP", disableExecuteApiEndpoint: !active,
});
const source = fs.readFileSync(path.join(__dirname, "src", "caja.py"), "utf8");
const wrapper = `

def operador(event, context):
    try:
        request = event["requestContext"]
        caller = request["authorizer"]["iam"]
        account = os.environ["ACCOUNT"]
        expected = os.environ["OPERATOR"]
        if (not expected or os.environ["ENABLED"] != "yes"
                or request["apiId"] != os.environ["API_ID"]
                or request["stage"] != "$default"
                or request["accountId"] != account
                or caller["accountId"] != account
                or expected.split(":")[4] != account
                or caller["userArn"] != expected):
            return _response("cerrado", code=403)
    except (KeyError, TypeError, IndexError, AttributeError):
        return _response("cerrado", code=403)
    return handler(event, context)
`;
const fn = new lambda.CfnFunction(stack, "Caja", {
  runtime: "python3.13", handler: "index.operador", code: {zipFile: source + wrapper},
  role: role.attrArn, memorySize: 256, timeout: 10,
  environment: {variables: {
    TABLE: table.ref, PEY_PARAM: parameter, ENABLED: active ? "yes" : "no",
    UNTIL: String(deadline), ACCOUNT: account, OPERATOR: operator, API_ID: gateway.ref,
  }},
});
const integration = new api.CfnIntegration(stack, "Proxy", {
  apiId: gateway.ref, integrationType: "AWS_PROXY", payloadFormatVersion: "2.0",
  integrationUri: `arn:${partition}:apigateway:${region}:lambda:path/2015-03-31/functions/${fn.attrArn}/invocations`,
  integrationMethod: "POST", timeoutInMillis: 11000,
});
const stage = new api.CfnStage(stack, "Principal", {
  apiId: gateway.ref, stageName: "$default", autoDeploy: true,
  defaultRouteSettings: {throttlingBurstLimit: 3, throttlingRateLimit: 1},
});
for (const action of ["emitir", "estado", "entregar"]) {
  const route = new api.CfnRoute(stack, "Ruta" + action, {
    apiId: gateway.ref, routeKey: "POST /caja/" + action, authorizationType: "AWS_IAM",
    target: "integrations/" + integration.ref,
  });
  stage.addResourceDependency(route);
  if (active) new lambda.CfnPermission(stack, "Acceso" + action, {
    action: "lambda:InvokeFunction", functionName: fn.attrArn,
    principal: "apigateway.amazonaws.com", sourceAccount: account,
    sourceArn: `arn:${partition}:execute-api:${region}:${account}:${gateway.ref}/$default/POST/caja/${action}`,
  });
}
if (active) {
  new cdk.CfnOutput(stack, "ApiId", {value: gateway.ref});
  new cdk.CfnOutput(stack, "CierreUnix", {value: String(deadline)});
}
app.synth();
console.log(path.resolve(outdir, name + ".template.json"));
