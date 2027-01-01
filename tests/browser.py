"""Ejercicio de la interfaz sobre el despliegue efímero de CI."""
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright, expect

dest=Path('test-results')
dest.mkdir(exist_ok=True)
errors=[]
write='--write' in sys.argv
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    p=browser.new_page(viewport={'width':1440,'height':1000}, locale='es-ES')
    p.on('pageerror',lambda e: errors.append(str(e)))
    p.set_default_timeout(10000)
    p.goto('http://127.0.0.1:8787')
    p.fill('#password', Path('datos/clave').read_text().strip())
    p.click('form button')
    p.wait_for_selector('.library-hero')
    p.screenshot(path=dest/'biblioteca.png',full_page=True)

    def act(a,v=None,container=''):
        arg=f'[data-val="{v}"]' if v is not None else ''
        p.locator(f'{container} [data-act="{a}"]'+arg+':visible').first.click()

    def go(s):
        if p.viewport_size['width']<=815:
            act('menu',container='#mobile')
        act('go',s,'#sidebar')

    for w,h in [(390,844),(1090,800),(1440,1000)]:
        p.set_viewport_size({'width':w,'height':h})
        for tab in ['lists','music','copy','broken','time','settings','catalog','downloads','home']:
            go(tab)
            if tab=='settings':
                p.screenshot(path=dest/f'conexiones-{w}.png',animations='disabled')
                act('connectionGuide','gotify')
                p.get_by_text('bash conectar.sh gotify').wait_for()
                act('close',container='.title')
            if tab=='copy':
                act('tab','acoustic')
                assert p.evaluate('document.documentElement.scrollWidth') <= w,(tab,w)
                if write and w==390:
                    act('audioInfo')
                    act('audioStart')
                    p.get_by_text('similitud',exact=False).first.wait_for(timeout=30000)
                    p.locator('.sound-track').first.wait_for()
                p.screenshot(path=dest/f'huellas-{w}.png',full_page=True,animations='disabled')
                act('tab','')
            if tab in ('downloads','home','copy'):
                p.screenshot(path=dest/f'{tab}-{w}.png',full_page=w>815,animations='disabled')
                if w==390 and tab in ('home','downloads'):
                    assert p.locator('#sidebar').bounding_box()['x'] < -200
                    act('go','downloads' if tab=='home' else 'home','#dock')
                    act('go',tab,'#dock')
            assert p.evaluate('document.documentElement.scrollWidth') <= w,(tab,w)
    act('theme',container='#sidebar')
    p.screenshot(path=dest/'oscuro.png',full_page=True,animations='disabled')
    act('theme',container='#sidebar')
    go('settings')
    if write:
        p.select_option('#probeFolder', 'Luz de enero')
        act('probe')
        p.wait_for_selector('#probeResult[data-ok=true]')
    else:
        assert not p.locator('[data-act=probe]').count()
    go('lists')
    p.fill('#query','enero')
    p.locator('tbody tr').first.click()
    act('transform','clean')
    p.wait_for_selector('[data-act=export]')
    if write:
        p.screenshot(path=dest/'limpieza.png',animations='disabled')
        act('apply')
        p.wait_for_selector('dialog',state='hidden')
        go('time')
        act('restore')
        act('apply')
        p.wait_for_selector('dialog',state='hidden')
    else:
        assert not p.locator('[data-act=apply]').count()
        act('close',container='.title')
    go('lists')
    act('merge')
    p.locator('.source:enabled').nth(0).check()
    p.locator('.source:enabled').nth(1).check()
    act('planMerge')
    p.wait_for_selector('[data-act=export]')
    act('close',container='.title')
    go('downloads')
    act('schedule',container='#head')
    p.wait_for_selector('#cron')
    if write:
        p.set_viewport_size({'width':390,'height':844})
        p.screenshot(path=dest/'horario-390.png',animations='disabled')
        p.set_viewport_size({'width':1440,'height':1000})
        p.fill('#cron','15 4 * * *')
        act('saveCron')
        p.wait_for_selector('dialog',state='hidden')
        p.get_by_text('Vuelta.wav', exact=True).first.wait_for()
        act('retry',container='#head')
        act('confirmRetry')
        p.get_by_text('Vuelta.wav',exact=True).wait_for(state='detached')
        p.wait_for_selector('dialog', state='hidden')
        act('tab','recent')
        p.get_by_text('Recuperada desde local', exact=False).first.wait_for()
    else:
        act('close',container='.title')
    if write:
        go('lists')
        p.fill('#query','Sesiones')
        p.locator('tbody tr').first.click()
        act('listReview')
        p.locator('.review-card').first.wait_for()
        assert p.locator('.review-card').count()==3
        assert p.locator('.review-card .kept').first.inner_text().startswith('FLAC')
        p.locator('.pick-group').first.check()
        p.locator('.review-card').nth(1).locator('.pick-group').check()
        p.locator('.review-card').nth(1).locator('.version-tile').nth(1).click()
        assert p.locator('.review-card').nth(1).locator('.kept').inner_text().startswith('MP3')
        p.wait_for_selector('#toast',state='hidden')
        p.locator('.review-config').evaluate('(el) => window.scrollBy(0,el.getBoundingClientRect().top-20)')
        p.screenshot(path=dest/'comparar.png',animations='disabled')
        p.set_viewport_size({'width':390,'height':844})
        assert p.evaluate('document.documentElement.scrollWidth') <= 390
        p.locator('.review-search').evaluate('(el) => window.scrollBy(0,el.getBoundingClientRect().top-24)')
        first=p.locator('.review-card').first
        assert first.bounding_box()['y'] >= p.locator('#reviewTools').bounding_box()['y']
        assert first.locator('.kept').bounding_box()['x'] < first.locator('.version-tile').nth(1).bounding_box()['x']
        p.screenshot(path=dest/'comparar-movil.png',animations='disabled')
        p.locator('.review-card').nth(2).locator('[data-act=reviewOne]').click()
        p.get_by_text('1 grupo ·',exact=False).first.wait_for()
        act('commitReview')
        p.wait_for_selector('dialog',state='hidden')
        expect(p.locator('.review-card')).to_have_count(2)
        expect(p.locator('.pick-group:checked')).to_have_count(2)
        expect(p.locator('.review-card').nth(1).locator('.kept')).to_contain_text('MP3')
        act('clearReview')
        p.fill('#query','Maqueta')
        p.locator('#pickAll').click()
        p.fill('#query','')
        assert p.locator('.pick-group:checked').count()==1
        assert p.locator('#pickAll').evaluate('(el) => el.indeterminate')
        p.locator('#pickAll').click()
        assert p.locator('.pick-group:checked').count()==2
        act('reviewBatch')
        p.wait_for_selector('[data-act=commitReview]')
        act('commitReview')
        p.wait_for_selector('dialog',state='hidden')
        p.get_by_text('Sin grupos para revisar',exact=True).wait_for()
        for expected in [2,3]:
            act('trashHistory')
            act('undoReview')
            act('commitReview')
            p.wait_for_selector('dialog',state='hidden')
            expect(p.locator('.review-card')).to_have_count(expected)
        assert p.locator('.review-card').count()==3
        act('reviewMode','disk')
        p.locator('.pick-group').first.check()
        act('reviewBatch')
        p.wait_for_selector('#ackTrash')
        assert p.locator('[data-act=commitReview]').is_disabled()
        expect(p.locator('dialog')).to_contain_text('Confirmo el traslado')
        p.check('#ackTrash')
        act('commitReview')
        p.wait_for_selector('dialog',state='hidden')
        expect(p.locator('.review-card')).to_have_count(2)
        act('trashHistory')
        act('undoReview')
        act('commitReview')
        p.wait_for_selector('dialog',state='hidden')
        expect(p.locator('.review-card')).to_have_count(3)
        print('Revisión individual, selección por filtro, lote, papelera y restauración correctos.')
    assert not errors,errors
    browser.close()
    print('Flujos de escritorio, móvil y descargas correctos',write)
