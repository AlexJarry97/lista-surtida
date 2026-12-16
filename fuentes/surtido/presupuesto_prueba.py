"""Prueba local del presupuesto y de la entrega. Sin guardar capturas ni recibos."""
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = Path(__file__).with_name('index.html').resolve().as_uri()


def probar(browser, ancho):
    context = browser.new_context(viewport={'width': ancho, 'height': 900}, offline=True)
    page = context.new_page()
    errores = []
    page.on('pageerror', lambda e: errores.append(str(e)))
    page.on('request', lambda r: errores.append(r.url) if not r.url.startswith('file:') else None)
    page.goto(URL)

    def cotizacion():
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        return page.evaluate('state.sale || quote(state)')

    def tocar(action, sku=None):
        selector = f'[data-action="{action}"]'
        if sku:
            selector += f'[data-sku="{sku}"]'
        page.locator(selector).click()

    control = page.locator('#budget-on')
    tope = page.locator('#budget')
    iniciar = page.locator('[data-action=open]')
    stock = page.evaluate('state.stock')
    assert not control.is_checked() and cotizacion()['amount'] == 16850
    control.check()
    for valor in ('-12', '', '1.234', '1e2', 'abc'):
        tope.fill(valor)
        assert iniciar.is_disabled() and page.locator('#budget-error').is_visible()
    tope.fill('0')
    assert iniciar.is_disabled() and cotizacion()['amount'] == 0
    tope.fill('6,49')
    assert iniciar.is_disabled()
    tope.fill('6.50')
    assert cotizacion()['bag'] == [['LA-2', 1]]

    tope.fill('100')
    assert all(sku != 'CU-R-V' for sku, _ in cotizacion()['bag'])
    tocar('swap', 'CU-R-A')
    assert cotizacion()['amount'] == 6550
    tocar('priority', 'CU-R-A')
    q = cotizacion()
    assert q['amount'] == 9400 and q['units'] == 4
    assert dict(q['bag']) == {'CU-R-A': 1, 'CU-R-V': 1, 'LA-2': 2}
    assert dict(q['deferred']) == {'CU-R-A': 1, 'CO-12': 1, 'RE-30': 1}
    assert q['unavailable'] == [['TI-13', 1]]
    assert '$6.00' in page.locator('#ticket .balance').inner_text()
    assert 'TI-13' not in page.locator('#ticket .later').inner_text()
    assert 'TI-13' in page.locator('#ticket .missing').inner_text()
    control.uncheck()
    assert cotizacion()['amount'] == 20750
    control.check()
    assert cotizacion() == q
    page.reload()
    assert cotizacion() == q

    tocar('open')
    assert control.is_disabled() and tope.is_disabled()
    assert page.locator('#row-CU-R-A .priority').is_disabled()
    tocar('cancel')
    assert cotizacion() == q and page.evaluate('state.stock') == stock
    tocar('open')
    tocar('confirm')
    assert page.evaluate('state.stock') == stock
    tocar('release')
    for sku, piezas in q['bag']:
        stock[sku] -= piezas
    assert page.evaluate('state.stock') == stock
    page.reload()
    assert cotizacion()['pending'] == q['pending']
    tocar('again')
    assert not control.is_checked()
    page.locator('#history').click()
    assert 'CO-12' in page.locator('#records .later').inner_text()
    assert 'TI-13' in page.locator('#records .missing').inner_text()
    page.locator('#close').click()
    assert not errores, errores
    context.close()
    print(f'{ancho} px: 4 piezas, $94 de $100, tres por presupuesto y una agotada.')


if __name__ == '__main__':
    with sync_playwright() as p:
        navegador = p.chromium.launch(channel='chrome', headless=True,
                                      args=['--disable-logging', '--disable-background-networking'])
        for ancho in (1366, 390, 320, 820):
            probar(navegador, ancho)
        navegador.close()
