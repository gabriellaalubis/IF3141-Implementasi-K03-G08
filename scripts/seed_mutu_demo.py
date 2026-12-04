"""Run via Odoo shell in an isolated local course/demo DB only.
This script never resets an existing account's password or alters existing orders.
"""
import base64
from datetime import date, timedelta
from odoo import fields

PASSWORD = 'MutuDemo2026!'  # intentionally public, synthetic local demo only
ROLES = {
    'admin': 'Alya Pramesti', 'customer': 'Nadia Putri',
    'designer': 'Bima Saputra', 'manager': 'Dimas', 'ceo': 'Ratih Kusuma',
    'cfo': 'Arif Wibowo', 'portal_owner': 'Pengelola Portal',
}
users = env['res.users'].sudo().with_context(no_reset_password=True, active_test=False)
created = {}
for role, name in ROLES.items():
    login = role + '@mutu.example.test'
    u = users.search([('login','=',login)], limit=1)
    if not u:
        u = users.create({'name':name,'login':login,'email':login,'password':PASSWORD,
                          'groups_id':[(6,0,[env.ref('base.group_portal').id,env.ref('mutu_design.group_'+role).id])],
                          'mutu_state':'active','mutu_privacy_at':fields.Datetime.now() if role=='customer' else False})
    elif not u.has_group('mutu_design.group_'+role):
        raise RuntimeError('Email demo sudah dipakai oleh peran lain; tidak diubah: '+login)
    if role=='customer' and not u.partner_id.mutu_consent_at: u.partner_id.write({'mutu_consent_at':fields.Datetime.now(),'mutu_consent_evidence':'Persetujuan data sintetis untuk demo'})
    created[role] = u
# Additional customer for isolation tests; not automatically exposed to first customer.
other = users.search([('login','=','customer2@mutu.example.test')], limit=1)
if not other:
    other = users.create({'name':'Raka Wijaya','login':'customer2@mutu.example.test','email':'customer2@mutu.example.test','password':PASSWORD,
                          'groups_id':[(6,0,[env.ref('base.group_portal').id,env.ref('mutu_design.group_customer').id])],
                          'mutu_state':'active','mutu_privacy_at':fields.Datetime.now()})
# Actual image from original mockup; a synthetic development reference, not a customer file.
from odoo.modules.module import get_module_resource
image_path = get_module_resource('mutu_design','static','src','preview.png')
with open(image_path,'rb') as stream: image_data=base64.b64encode(stream.read())
order_model = env['mutu.order'].sudo()
brief_model = env['mutu.brief'].sudo()
for code,product,customer,kind,stage in [
    ('MT-2026-041','Vas Arunika',created['customer'],'B2B','review'),
    ('MT-2026-042','Lampu Meja Senja',other,'B2C','review'),
    ('MT-2026-043','Plakat Nusa',created['customer'],'B2C','brief'),
    ('MT-2026-038','Wadah Awan',created['customer'],'B2C','approved'),
]:
    if order_model.search_count([('name','=',code)]): continue
    now=fields.Datetime.now(); complete=stage!='brief'
    o=order_model.create({'name':code,'product':product,'customer_id':customer.partner_id.id,'admin_id':created['admin'].id,'kind':kind,'state':stage,'terms':complete,'terms_at':now if complete else False,'terms_evidence':'Data contoh demo' if complete else False,'ownership_terms':'Data contoh: desain untuk pesanan ini, penggunaan di luar pesanan memerlukan izin.' if kind=='B2B' else False,'limit':2,'approved_at':now if stage=='approved' else False})
    b=brief_model.create({'order_id':o.id,'description':'Suvenir meja untuk koleksi Ruang Nusa.' if complete else '', 'dimensions':'20 x 15 cm' if complete else '', 'product_type':product,'quantity':1,'due':date.today()+timedelta(days=7),'state':'complete' if complete else 'draft'})
    if complete:
        env['mutu.reference'].sudo().create({'brief_id':b.id,'name':'referensi-demo.png','data':image_data})
        env['mutu.assignment'].sudo().create({'order_id':o.id,'designer_id':created['designer'].id,'priority':'normal','target':date.today()+timedelta(days=5),'started_at':now-timedelta(days=3)})
        env['mutu.version'].sudo().create({'order_id':o.id,'designer_id':created['designer'].id,'number':1,'name':'desain-demo.png','data':image_data,'preview_name':'pratinjau-demo.png','preview':image_data,'note':'Konsep awal. Data contoh untuk demo tugas besar.','approved_by':customer.id if stage=='approved' else False,'approved_at':now if stage=='approved' else False})
    env['mutu.audit'].sudo().create({'order_id':o.id,'actor_id':created['admin'].id,'action':'Data contoh demo','after':stage})
# Set up separate native backend demo entry only for technical administrator, not business users.
env.cr.commit()
print('MUTU: akun dan data demo sintetis tersedia. Buka http://localhost:8069/mutu/login')
print('Password akun yang baru dibuat:',PASSWORD)
print('Akun yang sudah ada tidak direset.')
