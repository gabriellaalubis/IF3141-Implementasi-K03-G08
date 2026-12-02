"""Optional standalone UI smoke test: pip install playwright; playwright install chromium."""
from pathlib import Path
import base64
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'custom_addons/mutu_design/static/src/index.html'
(ROOT / 'docs/preview').mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    import os
    opts = {'headless': True}
    if os.getenv('CHROMIUM_PATH'):
        opts['executable_path'] = os.environ['CHROMIUM_PATH']
    browser = p.chromium.launch(**opts)
    page = browser.new_page(viewport={'width': 1440, 'height': 1100})
    errors = []
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    html = UI.read_text()
    html = html.replace('<link rel="stylesheet" href="style.css">', "<style>" + (UI.parent / "style.css").read_text() + "</style>")
    html = html.replace('<script src="app.js"></script>', "<script>" + (UI.parent / "app.js").read_text() + "</script>")
    for name in ("logo.png", "preview.png"):
        uri = "data:image/png;base64," + base64.b64encode((UI.parent / name).read_bytes()).decode()
        html = html.replace(name, uri)
    page.set_content(html)
    assert page.locator('#orderrows tr').count() == 4
    page.screenshot(path=str(ROOT / 'docs/preview/orders.png'))
    page.locator('#search').fill('Arunika')
    assert page.locator('#orderrows tr').count() == 1
    page.select_option('#role', 'customer')
    page.locator('[data-order="041"]').first.click()
    page.screenshot(path=str(ROOT / 'docs/preview/brief.png'))
    page.locator('.tabs [data-tab="version"]').click()
    page.screenshot(path=str(ROOT / 'docs/preview/version.png'))
    for text in ['Pertama', 'Kedua']:
        page.locator('[name=kind]').select_option('Permintaan revisi')
        page.locator('[name=message]').fill(text)
        page.locator('#feedback-form button').click()
    assert page.evaluate('used()') == 1
    assert page.evaluate('versions[0].feedback.length') == 2
    page.select_option('#role', 'designer')
    page.locator('[data-order="041"]').first.click()
    page.locator('.tabs [data-tab="version"]').click()
    page.locator('[data-act=upload]').click()
    page.locator('[name=file]').set_input_files({'name':'test.stl','mimeType':'application/octet-stream','buffer':b'demo'})
    page.locator('[name=comment]').fill('Hasil perbaikan')
    page.locator('#confirmmodal').click()
    assert page.evaluate('versions.length') == 2
    assert page.evaluate('rounds[0].state') == 'Selesai'
    page.select_option('#role', 'customer')
    page.locator('[data-order="041"]').first.click()
    page.locator('.tabs [data-tab="version"]').click()
    page.locator('[name=kind]').select_option('Permintaan revisi')
    page.locator('[name=message]').fill('Perbaikan V2')
    page.locator('#feedback-form button').click()
    assert page.evaluate('used()') == 2
    page.select_option('#role','admin')
    page.select_option('#scenario','limit')
    page.locator('nav [data-go=revision]').click()
    page.screenshot(path=str(ROOT / 'docs/preview/revisions.png'))
    page.locator('[data-act=decision]').click()
    page.locator('[name=reason]').fill('Disetujui CEO — fixture')
    page.locator('#confirmmodal').click()
    assert page.evaluate('used()') == 3
    assert page.evaluate('limit') == 3
    page.locator('nav [data-go=accounts]').click()
    page.screenshot(path=str(ROOT / 'docs/preview/accounts.png'))
    for route,filename in [('board','kanban'),('external','external'),('notifications','notifications')]:
        page.locator(f'nav [data-go={route}]').click()
        page.screenshot(path=str(ROOT / f'docs/preview/{filename}.png'))
    page.locator('nav [data-go=external]').click()
    page.locator('[data-act=external]').click()
    page.locator('[name=text]').fill('Informasi ukuran dari kanal eksternal')
    page.locator('#confirmmodal').click()
    assert page.evaluate('comms.length') == 1
    for r in ['admin','owner','customer','designer','manager','ceo','cfo']:
        page.select_option('#role',r)
        for route in page.evaluate('access[role]'):
            page.locator(f'nav [data-go={route}]').click()
            assert page.locator('main h1').count() > 0
    page.select_option('#role','ceo')
    page.screenshot(path=str(ROOT / 'docs/preview/reports.png'))
    page.locator('[data-go=login]').click()
    page.screenshot(path=str(ROOT / 'docs/preview/login.png'))
    page.locator('[data-go=activation]').click()
    assert page.locator('main h2').inner_text() == 'Aktivasi Akun'
    page.screenshot(path=str(ROOT / 'docs/preview/activation.png'))
    page.locator('main [data-go=login]').click()
    page.locator('[name=email]').fill('demo@example.test')
    page.locator('[name=password]').fill('dummy-only')
    page.locator('[name=outcome]').select_option('Akses ditolak')
    page.locator('#auth-form button').click()
    assert page.locator('main h1').inner_text() == 'Akses ditolak'
    page.screenshot(path=str(ROOT / 'docs/preview/denied.png'))
    assert not errors, errors
    browser.close()
print('PASS: navigation, role views, search, version/revision loop, additional decision, account/report/auth screens')
