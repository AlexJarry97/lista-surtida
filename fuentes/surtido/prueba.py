"""QA reproducible en Chrome local sin acceso a internet."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json

ROOT = Path(__file__).resolve().parent
URL = (ROOT/'index.html').as_uri()

def run(browser, width):
    context = browser.new_context(viewport={"width": width, "height": 900}, offline=True)
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: errors.append(r.url) if not r.url.startswith('file:') else None)
    page.set_default_timeout(3500)
    page.goto(URL)
    def tap(action, sku=''):
        suffix = f'[data-sku="{sku}"]' if sku else ''
        page.locator(f'[data-action="{action}"]{suffix}').click()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), action
    def snapshot():
        return page.evaluate('JSON.parse(JSON.stringify(state))')
    def total():
        return page.locator('.total').inner_text()
    def pending():
        return page.locator('#ticket .todo').inner_text()
    original = snapshot()['stock']
    assert total()=='$168.50' and 'CU-R-A' in pending() and 'TI-13' in pending()
    if width==1366:
        page.screenshot(path=ROOT/'mostrador.png',full_page=True)
    for g in '124563':
        page.select_option('#grade',g)
        assert page.locator('.row').count()==5
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    tap('swap','CU-R-A')
    assert total()=='$207.50' and 'CU-R-A' not in pending()
    tap('plus','CU-R-A')
    assert total()=='$168.50' and not page.locator('.swap').count()
    tap('minus','CU-R-A')
    assert not page.locator('.swap input').is_checked()
    tap('swap','CU-R-A')
    tap('plus','LA-2')
    assert total()=='$201.00'
    tap('open')
    assert page.locator('#grade').is_disabled()
    page.evaluate("change('release',null,state.sale.id)")
    assert snapshot()['stock']==original and snapshot()['step']=='waiting'
    tap('cancel')
    assert snapshot()['stock']==original and total()=='$201.00'
    tap('open')
    tap('confirm')
    assert snapshot()['stock']==original and snapshot()['step']=='ready'
    tap('release')
    delivered = snapshot()
    assert len(delivered['history'])==1
    assert delivered['stock']==dict(original, **{'CU-R-A':0,'CU-R-V':4,'LA-2':12,'CO-12':3,'RE-30':2})
    assert delivered['sale']['pending']==[['TI-13',1]] and delivered['sale']['units']==6
    page.evaluate("change('confirm',null,'LS-041'); change('release',null,'LS-041')")
    page.reload()
    assert snapshot()==delivered
    if width==390:
        page.locator('#ticket').scroll_into_view_if_needed()
        page.screenshot(path=ROOT/'movil.png')
    tap('again')
    assert '3 × Cuaderno' in pending() and total()=='$84.50'
    page.locator('#history').click()
    assert 'TI-13' in page.locator('#records').inner_text()
    page.locator('#close').click()
    for sku,n in [('CU-R-A',3),('LA-2',2),('CO-12',1),('TI-13',1),('RE-30',1)]:
        for _ in range(n):
            tap('plus',sku)
    assert total()=='$0.00' and page.locator('[data-action="open"]').is_disabled()
    assert not errors, errors
    context.close()
    return {'ancho':width,'grados':6,'total_mxn':201,'entregas':1,'piezas':6,'pendientes':['TI-13'],'errores_y_red':errors}

if __name__=='__main__':
    with sync_playwright() as p:
        browser=p.chromium.launch(channel='chrome',headless=True,args=['--disable-logging','--disable-background-networking'])
        report={'chrome':browser.version,'file':True,'offline':True,'casos':[run(browser,w) for w in (1366,390,320,820)]}
        browser.close()
        (ROOT/'qa.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print(report)
