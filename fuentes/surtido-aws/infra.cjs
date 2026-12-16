"use strict";
const assert = require("node:assert/strict");
const {execFileSync} = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const cdk = require("aws-cdk-lib");
const {aws_iam: iam, aws_lambda: lambda, aws_apigatewayv2: http, Fn} = cdk;

const {paths, code} = JSON.parse(execFileSync("python", ["-B", "empaquetar.py"], {
  cwd: __dirname, encoding: "utf8", windowsHide: true,
}));
const name = "ListaSurtidaWebEjemplo";
const outdir = path.join(__dirname, "cdk.out");
const app = new cdk.App({outdir, analyticsReporting: false, treeMetadata: false});
const stack = new cdk.Stack(app, name, {
  env: {region: "us-east-2"},
  synthesizer: new cdk.BootstraplessSynthesizer(),
  description: "Lista Surtida - public practice and IAM-only inventory, without payment processing",
});

// La plantilla nunca recibe el token. Una configuración parcial también cierra la consulta.
const tokenPath = "/ejemplo/lista-surtida/shopify";
const param = (id, props) => new cdk.CfnParameter(stack, id, {
  type: "String", default: "", ...props,
}).valueAsString;
const variables = {
  SHOP: param("ShopDomain", {allowedPattern: "(?:[a-z0-9](?:[-a-z0-9]{0,61}[a-z0-9])?\\.myshopify\\.com)?"}),
  LOCATION: param("LocationId", {allowedPattern: "(?:[1-9][0-9]{0,19})?"}),
  TOKEN_PARAMETER: param("TokenParameter", {allowedValues: ["", tokenPath]}),
};
const configured = new cdk.CfnCondition(stack, "ConTienda", {
  expression: Fn.conditionAnd(...Object.values(variables).map(value =>
    Fn.conditionNot(Fn.conditionEquals(value, "")))),
});
const role = new iam.CfnRole(stack, "Runtime", {
  assumeRolePolicyDocument: {Version: "2012-10-17", Statement: [{
    Effect: "Allow", Principal: {Service: "lambda.amazonaws.com"}, Action: "sts:AssumeRole",
  }]},
});
const readToken = new iam.CfnPolicy(stack, "LecturaToken", {
  policyName: "SoloTokenListaSurtida", roles: [role.ref],
  policyDocument: {Version: "2012-10-17", Statement: [{
    Effect: "Allow", Action: "ssm:GetParameter",
    Resource: Fn.sub("arn:${AWS::Partition}:ssm:us-east-2:${AWS::AccountId}:parameter" + tokenPath),
  }]},
});
readToken.cfnOptions.condition = configured;
const fn = new lambda.CfnFunction(stack, "Lista", {
  code: {zipFile: code}, handler: "index.handler", runtime: "python3.13",
  memorySize: 128, timeout: 15, role: role.attrArn, environment: {variables},
});

const api = new http.CfnApi(stack, "Api", {name, protocolType: "HTTP"});
const integration = new http.CfnIntegration(stack, "Proxy", {
  apiId: api.ref, integrationType: "AWS_PROXY", integrationUri: fn.attrArn,
  payloadFormatVersion: "2.0", timeoutInMillis: 16000,
});
new lambda.CfnPermission(stack, "DesdeEstaApi", {
  action: "lambda:InvokeFunction", functionName: fn.attrArn, principal: "apigateway.amazonaws.com",
  sourceAccount: cdk.Aws.ACCOUNT_ID,
  sourceArn: Fn.sub("arn:${AWS::Partition}:execute-api:us-east-2:${AWS::AccountId}:${Api}/$default/GET/*"),
});
const stage = new http.CfnStage(stack, "Demo", {
  apiId: api.ref, stageName: "$default", autoDeploy: true,
  defaultRouteSettings: {throttlingBurstLimit: 20, throttlingRateLimit: 10},
  routeSettings: {"GET /inventario": {ThrottlingBurstLimit: 2, ThrottlingRateLimit: 1}},
});
for (const ruta of [...paths, "/inventario"]) {
  const route = new http.CfnRoute(stack, "Get" + (ruta.replace(/[^a-zA-Z0-9]/g, "") || "Inicio"), {
    apiId: api.ref, routeKey: "GET " + ruta,
    authorizationType: ruta === "/inventario" ? "AWS_IAM" : "NONE",
    target: "integrations/" + integration.ref,
  });
  stage.addResourceDependency(route);
}
new cdk.CfnOutput(stack, "ApiId", {value: api.ref});
app.synth();

const template = path.join(outdir, name + ".template.json");
const size = fs.statSync(template).size;
assert(size < 51000, "Plantilla demasiado grande para envío directo: " + size + " bytes");
execFileSync("python", ["-B", "-m", "unittest", "-q", "test_lista", "test_plantilla"], {
  cwd: __dirname, stdio: "inherit", windowsHide: true,
});
console.log(name + " · " + size + " bytes · " + paths.length + " GET públicos · 1 GET con IAM");
