from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import patch
import base64
import io
from werkzeug.datastructures import FileStorage
from odoo.tests.common import TransactionCase, tagged
from odoo import fields
from odoo.exceptions import AccessError
from ..controllers import live

@tagged('post_install','-at_install')
class TestMutuWorkflow(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.users={}
        for role in live.ROLES:
            cls.users[role]=cls.env['res.users'].with_context(no_reset_password=True).create({'name':'Test '+role,'login':'test_'+role+'@example.test','email':'test_'+role+'@example.test','password':'TestMutu2026','groups_id':[(6,0,[cls.env.ref('base.group_portal').id,cls.env.ref('mutu_design.group_'+role).id])],'mutu_privacy_at':fields.Datetime.now()})
        cls.order=cls.env['mutu.order'].create({'name':'TEST-01','product':'Test desain','customer_id':cls.users['customer'].partner_id.id,'admin_id':cls.users['admin'].id,'limit':1})
        cls.env['mutu.brief'].create({'order_id':cls.order.id})
        cls.other=cls.env['mutu.order'].create({'name':'TEST-02','product':'Lainnya','customer_id':cls.env['res.partner'].create({'name':'Lain'}).id})
        cls.env['mutu.brief'].create({'order_id':cls.other.id})
    def run_as(self,role,op,data=None,read=False,files=None):
        request=SimpleNamespace(env=self.env(user=self.users[role].id),httprequest=SimpleNamespace(files=files or {}))
        with patch.object(live,'request',request):
            s=live.Service(); payload={'id':self.order.id,'op':op,**(data or {})}
            with self.env.cr.savepoint(): return s.read(payload) if read else s.mutate(payload)
    def start_design(self):
        self.run_as('customer','brief',{'description':'Vas','dimensions':'20 cm','due':str(date.today()+timedelta(days=5)),'quantity':2,'product_type':'Vas'},files={'file':FileStorage(stream=io.BytesIO(b'%PDF-1.4\n'),filename='ref.pdf')})
        self.run_as('admin','check',{'result':'complete','note':'Lengkap'})
        self.run_as('customer','terms')
        self.run_as('manager','assign',{'designer':self.users['designer'].id,'target':str(date.today()+timedelta(days=4)),'priority':'high'})
        self.run_as('designer','status',{'state':'work'})
    def upload(self):
        self.run_as('designer','upload',{'note':'Versi desain'},files={'file':FileStorage(stream=io.BytesIO(b'%PDF-1.4\n'),filename='desain.pdf')})
        return self.order._latest()
    def test_full_workflow(self):
        self.start_design(); v1=self.upload()
        self.run_as('customer','feedback',{'version':v1.id,'kind':'revision','text':'Perbaiki dimensi'})
        self.run_as('customer','feedback',{'version':v1.id,'kind':'revision','text':'Tambahan pada versi sama'})
        self.assertEqual(self.order._used(),1)
        self.assertEqual(self.env['mutu.feedback'].search_count([('version_id','=',v1.id)]),2)
        self.run_as('designer','status',{'state':'work'}); v2=self.upload()
        self.assertEqual(v2.number,2)
        self.assertEqual(self.env['mutu.round'].search([('version_id','=',v1.id)]).state,'done')
        self.run_as('customer','feedback',{'version':v2.id,'kind':'revision','text':'Tambahan'})
        self.assertEqual(self.order.state,'pending'); self.assertEqual(self.order._used(),1)
        with self.assertRaises(AccessError): self.run_as('designer','status',{'state':'work'})
        self.run_as('admin','decision',{'decision':'accept','reason':'Keputusan CEO eksternal','extra':2})
        self.assertEqual(self.order.limit,3); self.assertEqual(self.order._used(),2)
        self.run_as('designer','status',{'state':'work'}); v3=self.upload()
        with self.assertRaises(AccessError): self.run_as('admin','approve',{'version':v3.id})
        self.run_as('customer','approve',{'version':v3.id})
        self.assertEqual(self.order.state,'approved'); self.assertEqual(v3.approved_by,self.users['customer'])
        self.assertTrue(self.env['mutu.notification'].search_count([('user_id','=',self.users['customer'].id)]))
        self.assertTrue(self.env['mutu.audit'].search_count([('order_id','=',self.order.id)]))
    def test_ownership_and_roles(self):
        with self.assertRaises(AccessError): self.run_as('customer','detail',{'id':self.other.id},read=True)
        with self.assertRaises(AccessError): self.run_as('customer','assign',{'designer':self.users['designer'].id})
        with self.assertRaises(AccessError): self.run_as('designer','detail',read=True)
        with self.assertRaises(AccessError): self.run_as('customer','report',{'start':'2026-11-01','end':'2026-11-30','role':'ceo'},read=True)
        with self.assertRaises(AccessError): self.env['mutu.order'].with_user(self.users['customer']).search([])
    def test_invalid_period(self):
        with self.assertRaises(AccessError): self.run_as('ceo','report',{'start':'2026-11-30','end':'2026-11-01','role':'ceo'},read=True)
    def test_terms_and_external(self):
        with self.assertRaises(AccessError): self.run_as('manager','assign',{'designer':self.users['designer'].id,'target':str(date.today()),'priority':'normal'})
        self.run_as('admin','external',{'channel':'WhatsApp','kind':'brief','text':'Informasi awal','received':'2026-11-14T10:00','version':''})
        self.assertEqual(self.env['mutu.communication'].search([('order_id','=',self.order.id)]).version_id.id,False)
