"""Browser-side contract only: mock transport, not an Odoo integration test.
Run with CHROMIUM_PATH=/usr/bin/chromium python tests/browser_live_contract.py.
"""
from pathlib import Path
import json
import os
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
src=root/'custom_addons/mutu_design/static/src'
output=root/'docs/preview_live_contract'; output.mkdir(parents=True,exist_ok=True)
order={'id':1,'code':'MT-2026-041','product':'Vas Arunika','customer':'Nadia Putri','kind':'B2B','state':'review','status':'Menunggu Tinjauan Pelanggan','brief':'Lengkap','designer':'Bima Saputra','designer_id':2,'target':'2026-12-10','due':'2026-12-12','priority':'normal','limit':2,'used':0,'terms':True,'ownership_terms':'Penggunaan sesuai pesanan','status_at':'2026-12-03 08:00:00','customer_email':'customer@mutu.example.test','customer_phone':'','description':'Suvenir meja','dimensions':'20 cm','quantity':1,'product_type':'Vas','note':'Lengkap','references':[],'versions':[{'id':11,'number':1,'name':'desain.png','preview':True,'preview_type':'png','image_url':'/mutu_design/static/src/preview.png','preview_url':'/mutu_design/static/src/preview.png','file_url':'/mutu_design/static/src/preview.png','note':'Konsep awal','approved':'','approved_by':'','feedback':[]}],'rounds':[],'history':[],'communications':[]}
role='admin'; errors=[]

def load(page,role):
    import base64
    # In-memory transport for browser contract; no HTTP server needed.
    fixture=json.dumps(order,ensure_ascii=False)
    mock="""const fixture=FIXTURE, role=ROLE; window.calls=[];
window.fetch=async (url,opts={})=>{const d=opts.body?JSON.parse(opts.body.get('payload')):{op:'bootstrap'}; if(opts.body && opts.body.get('csrf_token')!=='contract-test')throw Error('CSRF missing');window.calls.push(d);let result;
if(d.op==='bootstrap')result={name:'Akun uji '+role,roles:[role],orders:['admin','manager','designer','customer'].includes(role)?[fixture]:[],designers:role==='manager'?[{id:2,name:'Bima Saputra'}]:[],notifications:[],accent:'',default_limit:2,brief_hint:'',notification_prefix:''};
else if(d.op==='detail')result=fixture;
else if(d.op==='feedback'){if(role!=='customer'||d.version!==11||d.id!==1)throw Error('Payload invalid');fixture.versions[0].feedback.push({kind:d.kind,text:d.text,author:'Nadia',source:'Portal'});fixture.state='revision';fixture.used=1;fixture.rounds=[{id:1,number:1,state:'active',decision:''}];result=true;}
else if(d.op==='report')result={metrics:{'Pekerjaan selesai':6,'Rata-rata durasi (hari)':3,'Putaran revisi':9},rows:[{label:'Desainer A',value:5,share:50}]};
else if(d.op==='accounts')result=[{id:5,name:'Pelanggan Uji',login:'customer@mutu.example.test',state:'active',roles:['customer']}];
else if(d.op==='account_logs'||d.op==='communications')result=[];else result=true;return {ok:true,redirected:false,json:async()=>({result})};};""".replace('FIXTURE',fixture).replace('ROLE',json.dumps(role))
    # Make image fixture embedded and preserve real CSS/JS sources.
    image='data:image/png;base64,'+base64.b64encode((src/'preview.png').read_bytes()).decode()
    logo='data:image/png;base64,'+base64.b64encode((src/'logo.png').read_bytes()).decode()
    mock=mock.replace('/mutu_design/static/src/preview.png',image)
    html=(src/'live.html').read_text().replace('__CSRF__','contract-test').replace('/mutu_design/static/src/logo.png',logo)
    html=html.replace('<link rel="stylesheet" href="/mutu_design/static/src/style.css">','<style>'+(src/'style.css').read_text()+'</style>')
    html=html.replace('<script src="/mutu_design/static/src/live.js"></script>','<script>'+mock+'</script><script>'+(src/'live.js').read_text()+'</script>')
    page.set_content(html)

with sync_playwright() as p:
    opts={'headless':True,'args':['--no-sandbox']}
    executable=os.getenv('CHROMIUM_PATH')
    if executable:opts['executable_path']=executable
    elif Path('/usr/bin/chromium').exists():opts['executable_path']='/usr/bin/chromium'
    browser=p.chromium.launch(**opts)
    page=browser.new_page(viewport={'width':1440,'height':1000}); page.on('pageerror',lambda e:errors.append(str(e)))
    for role in ['admin','customer','designer','manager','ceo','cfo','portal_owner']:
        page.goto('about:blank');load(page,role);page.wait_for_selector('h1')
        expected={'admin':'Pesanan','customer':'Pesanan','designer':'Pesanan','manager':'Pesanan','ceo':'Laporan','cfo':'Laporan','portal_owner':'Akun dan Hak Akses'}
        assert page.locator('h1').inner_text()==expected[role],(role,page.locator('h1').inner_text())
        if role=='admin':
            page.locator('#search').fill('tidak ada'); assert page.locator('#rows tbody tr').count()==0
            page.locator('#search').fill('Arunika'); assert page.locator('#rows tbody tr').count()==1
            page.screenshot(path=str(output/'orders_fixture.png'))
            page.locator('[data-nav="external"]').click();page.wait_for_selector('h1:text("Pencatatan Masukan")')
            page.locator('[data-nav="accounts"]').click();page.wait_for_selector('h1:text("Akun dan Hak Akses")')
        if role=='customer':
            assert page.locator('[data-nav="accounts"]').count()==0
            page.locator('[data-order="1"]').first.click();page.wait_for_selector('[data-tab="version"]');page.locator('[data-tab="version"]').click();page.wait_for_selector('[data-action="feedback"]')
            page.screenshot(path=str(output/'version_fixture.png'))
            page.locator('[data-action="feedback"]').click();page.locator('[name=kind]').select_option('revision');page.locator('[name=text]').fill('Uji kirim masukan');page.locator('#modalform button[type=submit]').click();page.wait_for_selector('text=Uji kirim masukan');assert page.evaluate("window.calls.some(x=>x.op==='feedback')")
        if role in ('ceo','cfo'):
            assert page.locator('[data-nav="orders"]').count()==0
            page.locator('#report-form button').click();page.wait_for_selector('#reportbody table');assert '9' in page.locator('#reportbody').inner_text()
            if role=='cfo':page.screenshot(path=str(output/'report_fixture.png'))
        if role=='portal_owner':
            page.locator('[data-nav="accounts"]').click();page.wait_for_selector('h2:text("Riwayat perubahan akun")');assert page.locator('[data-user="5"]').count()==1
    assert not errors,errors
    browser.close()
print('Browser contract passed: seven role navigations, search, feedback payload+render, reports, accounts, no JS page errors. Transport mocked; database NOT tested.')
