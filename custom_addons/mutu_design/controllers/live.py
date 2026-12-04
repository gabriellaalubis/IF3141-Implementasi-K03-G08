"""Authenticated portal. Business records have no general RPC ACL; all operations pass this policy."""
import base64
import hashlib
import hmac
import time
import csv
import io
from collections import Counter
from datetime import datetime
from odoo import SUPERUSER_ID
from ..models.rules import new_round_state, can_update_status, status_bucket
import json
import secrets
import re
import html
import logging
from psycopg2 import IntegrityError
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote
from odoo import fields, http
from odoo.http import request
from odoo.exceptions import AccessDenied, AccessError, UserError, ValidationError
from ..models.auth import password_valid
from werkzeug.utils import secure_filename

ROLES = {'admin':'Admin','customer':'Pelanggan','designer':'3D Designer','manager':'3D Manager','ceo':'CEO','cfo':'CFO','portal_owner':'Penanggung Jawab Portal'}
EXT = {'jpg','jpeg','png','pdf','stl','obj','3mf'}

def require(condition, message='Akses ditolak.'):
    if not condition:
        raise AccessError(message)

def text(d, key):
    value = str(d.get(key) or '').strip()
    if not value or len(value)>20000:
        raise ValidationError('Lengkapi '+key+'.')
    return value

def file_value(name, optional=False, allowed=EXT):
    f = request.httprequest.files.get(name)
    if not f or not f.filename:
        if optional: return {}
        raise ValidationError('Berkas wajib diunggah.')
    filename = secure_filename(f.filename)
    if '.' not in filename or filename.rsplit('.',1)[-1].lower() not in allowed:
        raise ValidationError('Format berkas tidak didukung.')
    max_file_size = 100 * 1024 * 1024
    content = f.read(max_file_size + 1)

    if not content:
        raise ValidationError('Berkas tidak boleh kosong.')

    if len(content) > max_file_size:
        raise ValidationError(
            'Ukuran berkas melebihi batas maksimum 100 MB.'
        )
    ext=filename.rsplit('.',1)[-1].lower()
    if ext in ('jpg','jpeg') and not content.startswith(b'\xff\xd8\xff'): raise ValidationError('Isi JPEG tidak valid.')
    if ext=='png' and not content.startswith(b'\x89PNG\r\n\x1a\n'): raise ValidationError('Isi PNG tidak valid.')
    if ext=='pdf' and not content.startswith(b'%PDF-'): raise ValidationError('Isi PDF tidak valid.')
    return {'name':filename,'data':base64.b64encode(content)}

class Service:
    def __init__(self):
        self.user = request.env.user
        self.roles = {r for r in ROLES if self.user.has_group('mutu_design.group_'+r)}
        require(self.roles and self.user.sudo().mutu_state=='active')
    def model(self,n): return request.env['mutu.'+n].with_user(SUPERUSER_ID)
    def has(self,*roles): return bool(self.roles.intersection(roles))
    def domain(self):
        if self.has('admin','manager'): return []
        domain=[]
        if self.has('customer'): domain.append(('customer_id','=',self.user.partner_id.id))
        if self.has('designer'): domain.append(('assignment_ids.designer_id','=',self.user.id))
        return (['|']+domain if len(domain)==2 else domain) or [('id','=',0)]
    def order(self,oid):
        o=self.model('order').search([('id','=',int(oid))]+self.domain(),limit=1)
        require(o); return o
    def audit(self,o,action,before='',after=''):
        self.model('audit').create({'order_id':o.id if o else False,'actor_id':self.user.id,'action':action,'before':str(before),'after':str(after)})
    def notify(self,o,message):
        prefix=request.env['ir.config_parameter'].sudo().get_param('mutu_design.notification_prefix',''); message=(prefix+' '+message).strip()
        users=request.env['res.users'].sudo().search([('partner_id','=',o.customer_id.id)]) | o.assignment_ids.mapped('designer_id') | o.admin_id
        users |= request.env.ref('mutu_design.group_manager').sudo().users
        for u in users.filtered(lambda x:x.active and x.mutu_state=='active' and (x.has_group('mutu_design.group_admin') or x.has_group('mutu_design.group_manager') or (x.has_group('mutu_design.group_customer') and x.partner_id==o.customer_id) or (x.has_group('mutu_design.group_designer') and x in o.assignment_ids.mapped('designer_id')))):
            self.model('notification').create({'user_id':u.id,'order_id':o.id,'text':message})
            if u.email and request.env['ir.config_parameter'].sudo().get_param('mutu_design.email_notifications')=='1':
                request.env['mail.mail'].sudo().create({'email_to':u.email,'subject':'MUTU: Aktivitas desain','body_html':'<p>'+__import__('html').escape(message)+'</p>'})
    def transition(self,o,state):
        old=o.state; o.write({'state':state,'status_at':fields.Datetime.now()}); self.audit(o,'Perubahan status',old,state); self.notify(o,'Status '+o.name+': '+dict(o._fields['state'].selection)[state])
    def feedback(self,o,v,d,source='Portal'):
        kind=d.get('kind'); require(kind in ('comment','revision') and o.terms); require(v.order_id==o); require(kind=='comment' or (o.state!='approved' and v==o._latest()),'Revisi hanya untuk versi terbaru yang belum disetujui.')
        if kind=='revision':
            r=self.model('round').search([('version_id','=',v.id)],limit=1)
            require(not r or r.state!='denied','Permintaan revisi pada versi ini telah ditolak.')
        self.model('feedback').create({'version_id':v.id,'author_id':self.user.id,'kind':kind,'text':text(d,'text'),'source':source})
        if kind=='revision':
            if not r:
                state=new_round_state(o._used(),o.limit)
                self.model('round').create({'version_id':v.id,'state':state,'accepted_at':fields.Datetime.now() if state=='active' else False})
                self.transition(o,'revision' if state=='active' else 'pending')
        self.audit(o,'Masukan desain',after=kind); self.notify(o,'Masukan baru '+o.name)
    def signed_url(self,kind,rid):
        expiry=int(time.time())+3600
        key=request.env['ir.config_parameter'].sudo().get_param('database.secret')
        require(key,'Konfigurasi secret basis data tidak tersedia.')
        payload=f'{self.user.id}:{kind}:{rid}:{expiry}'
        sig=hmac.new(key.encode(),payload.encode(),hashlib.sha256).hexdigest()
        route=f'/mutu/image/{rid}' if kind=='image' else f'/mutu/file/{kind}/{rid}'
        return f'{route}?expires={expiry}&signature={sig}'
    def verify_url(self,kind,rid,expires,signature):
        try: expiry=int(expires)
        except (ValueError,TypeError): raise AccessError('Tautan tidak valid.')
        require(int(time.time())<=expiry<=int(time.time())+86400,'Tautan sudah kedaluwarsa.')
        key=request.env['ir.config_parameter'].sudo().get_param('database.secret')
        require(key)
        expected=hmac.new(key.encode(),f'{self.user.id}:{kind}:{rid}:{expiry}'.encode(),hashlib.sha256).hexdigest()
        require(hmac.compare_digest(expected,str(signature or '')),'Tautan tidak valid.')
    def serialize(self,o,detail=False):
        b=o.brief_ids[:1]; a=o.assignment_ids[:1]
        result={'id':o.id,'code':o.name,'product':o.product,'customer':o.customer_id.name,'customer_email':o.customer_id.email or '', 'customer_phone':o.customer_id.phone or '', 'kind':o.kind,'state':o.state,'status':'Dalam Antrean' if o.state=='queue' and a else dict(o._fields['state'].selection)[o.state],'brief':dict(b._fields['state'].selection).get(b.state,'Belum Diajukan'),'designer':a.designer_id.name or 'Belum ditugaskan','designer_id':a.designer_id.id or False,'target':str(a.target or ''),'due':str(b.due or ''),'priority':a.priority or 'normal','limit':o.limit,'used':o._used(),'terms':o.terms,'ownership_terms':o.ownership_terms or '', 'status_at':str(o.status_at or '')}
        if detail:
            result.update(description=b.description or '',dimensions=b.dimensions or '',quantity=b.quantity or 1,product_type=b.product_type or '',note=b.note or '',references=[{'id':r.id,'name':r.name,'url':self.signed_url('reference',r.id)} for r in self.model('reference').search([('brief_id','=',b.id)])], versions=[{'id':v.id,'number':v.number,'name':v.name,'preview':bool(v.preview_name),'preview_url':self.signed_url('preview',v.id) if v.preview_name else '', 'image_url':self.signed_url('image',v.id) if v.preview_name else '', 'file_url':self.signed_url('version',v.id), 'preview_type':(v.preview_name or '').rsplit('.',1)[-1].lower(),'note':v.note,'designer':v.designer_id.name,'uploaded':str(v.create_date),'approved':str(v.approved_at or ''),'approved_by':v.approved_by.name or '','feedback':[{'kind':f.kind,'text':f.text,'author':f.author_id.name,'source':f.source} for f in self.model('feedback').search([('version_id','=',v.id)])]} for v in o.version_ids.sorted('number')],rounds=[{'id':r.id,'number':r.version_id.number,'state':r.state,'decision':r.decision or ''} for r in self.model('round').search([('version_id.order_id','=',o.id)])],communications=[{'channel':c.channel,'kind':c.kind,'text':c.text,'date':str(c.received_at),'version':c.version_id.number or False,'author':c.author_id.name} for c in self.model('communication').search([('order_id','=',o.id)],order='id desc')] if self.has('admin','manager','designer') else [], history=[{'action':h.action,'actor':h.actor_id.name,'date':str(h.create_date),'after':h.after or '' if self.has('admin','manager') and h.action=='Perubahan status' else ''} for h in self.model('audit').search([('order_id','=',o.id)],order='id desc')])
        return result
    def snapshot(self,o):
        def scrub(obj):
            if isinstance(obj,dict): return {k:scrub(v) for k,v in obj.items() if k!='history' and k!='url' and not k.endswith('_url')}
            if isinstance(obj,list): return [scrub(v) for v in obj]
            return obj
        return json.dumps(scrub(self.serialize(o,True)),ensure_ascii=False,default=str)
    def read(self,d):
        op=d.get('op')
        if op=='bootstrap':
            config=request.env['ir.config_parameter'].sudo(); return {'name':self.user.name,'roles':sorted(self.roles),'accent':self.user.sudo().mutu_accent or '', 'default_limit':int(config.get_param('mutu_design.default_limit','2')), 'brief_hint':config.get_param('mutu_design.brief_hint',''), 'notification_prefix':config.get_param('mutu_design.notification_prefix',''),'orders':[self.serialize(o) for o in self.model('order').search(self.domain(),order='id desc')],'designers':[{'id':u.id,'name':u.name} for u in request.env.ref('mutu_design.group_designer').sudo().users.filtered(lambda u:u.active and u.mutu_state=='active')] if self.has('manager') else [],'notifications':[{'id':n.id,'text':n.text,'read':n.read,'order':n.order_id.id} for n in self.model('notification').search([('user_id','=',self.user.id),('order_id','in',self.model('order').search(self.domain()).ids)],order='id desc')]}
        if op=='detail': return self.serialize(self.order(d['id']),True)
        if op=='accounts':
            require(self.has('admin','portal_owner'))
            users=request.env['res.users'].sudo().with_context(active_test=False).search([])
            groups={r:request.env.ref('mutu_design.group_'+r).id for r in ROLES}
            return [{'id':u.id,'name':u.name,'login':u.login,'state':u.mutu_state,'roles':[r for r,g in groups.items() if g in u.groups_id.ids]} for u in users if any(g in u.groups_id.ids for g in groups.values()) and (self.has('portal_owner') or groups['customer'] in u.groups_id.ids)]
        if op=='account_logs':
            require(self.has('portal_owner')); return [{'action':a.action,'actor':a.actor_id.name,'date':str(a.create_date),'before':a.before or '', 'after':a.after or ''} for a in self.model('audit').search([('action','in',['Akun internal dibuat','Undangan akun','Aktivasi akun'])],order='id desc',limit=200) | self.model('audit').search([('action','=like','Perubahan akses %')],order='id desc',limit=200)]
        if op=='communications':
            require(self.has('admin')); return [{'order':c.order_id.name,'channel':c.channel,'text':c.text,'kind':c.kind,'date':str(c.received_at),'author':c.author_id.name,'version':c.version_id.number or False} for c in self.model('communication').search([],order='id desc')]
        if op=='report':
            require(self.has('ceo','cfo')); start=fields.Date.to_date(d['start']); end=fields.Date.to_date(d['end']); require(start and end and start<=end,'Periode tidak valid.')
            lower=fields.Datetime.to_datetime(start)-timedelta(hours=7)
            upper=fields.Datetime.to_datetime(end+timedelta(days=1))-timedelta(hours=7)
            rows=self.model('order').search([('registered_at','<',upper),'|',('approved_at','=',False),('approved_at','>=',lower)])
            done=rows.filtered(lambda o:o.approved_at and lower<=o.approved_at<upper)
            history=self.model('audit').search([('order_id','in',rows.ids),('action','=','Perubahan status'),('create_date','<',upper)],order='create_date desc,id desc')
            states={}
            for h in history: states.setdefault(h.order_id.id,h.after)
            counts=Counter(status_bucket(states.get(o.id,o.state if o.status_at and o.status_at<upper else 'brief')) for o in rows)
            total=len(rows)
            def pct(n): return round(n*100/total,1) if total else 0
            # Assignment snapshots are stored in audit entries, so reassignments after the end date do not alter earlier workload reports.
            assignments={}
            for h in self.model('audit').search([('order_id','in',rows.ids),('action','=','assign'),('create_date','<',upper)],order='create_date desc,id desc'):
                if h.order_id.id not in assignments:
                    try:
                        snap=json.loads(h.after); assignments[h.order_id.id]=(snap.get('designer_id'),snap.get('target'))
                    except (ValueError,TypeError): pass
            for o in rows:
                a=o.assignment_ids[:1]
                if a and a.assigned_at<upper: assignments.setdefault(o.id,(a.designer_id.id,str(a.target)))
            def target(o):
                v=assignments.get(o.id,(False,False))[1]; return fields.Date.to_date(v) if v else None
            def local_day(dt): return (dt+timedelta(hours=7)).date()
            if d.get('role')=='ceo' or (not d.get('role') and self.has('ceo')):
                require(self.has('ceo'))
                return {'metrics':{'Pekerjaan dalam periode':total,'Selesai':len(done),'Selesai sesuai target':sum(1 for o in done if target(o) and local_day(o.approved_at)<=target(o)),'Selesai melewati target':sum(1 for o in done if target(o) and local_day(o.approved_at)>target(o)),'Belum selesai melewati target':sum(1 for o in rows if o not in done and target(o) and target(o)<end),'Persentase selesai':pct(len(done))},'rows':[{'label':key,'value':counts[key],'share':pct(counts[key])} for key in ('Selesai','Sedang dikerjakan','Belum dikerjakan')]}
            require(self.has('cfo') and d.get('role') in (None,'cfo'))
            durations=[(o.approved_at-o.assignment_ids[0].started_at).total_seconds()/86400 for o in done if o.assignment_ids and o.assignment_ids[0].started_at]
            rounds=self.model('round').search_count([('version_id.order_id','in',rows.ids),('accepted_at','>=',lower),('accepted_at','<',upper)])
            load=Counter(v[0] for v in assignments.values() if v[0]); assigned_total=sum(load.values())
            return {'metrics':{'Pekerjaan selesai':len(done),'Rata-rata durasi (hari)':round(sum(durations)/len(durations),2) if durations else 0,'Putaran revisi':rounds},'rows':[{'label':request.env['res.users'].sudo().browse(uid).name,'value':n,'share':round(n*100/assigned_total,1)} for uid,n in load.items()]}
        raise ValidationError('Operasi tidak dikenal.')
    def mutate(self,d):
        op=d.get('op')
        if op=='create_order':
            require(self.has('admin')); email=text(d,'email').lower(); require(re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email),'Email tidak valid.'); matches=request.env['res.partner'].sudo().search([('email','=',email)],limit=2); require(len(matches)<=1,'Terdapat kontak ganda untuk email ini.'); partner=matches[:1]; require(not partner or not any(u._mutu_account() and not u.has_group('mutu_design.group_customer') for u in partner.user_ids),'Email terdaftar sebagai akun internal.')
            if not partner: partner=request.env['res.partner'].sudo().create({'name':text(d,'customer'),'email':email,'phone':str(d.get('phone') or ''),'mutu_consent_evidence':text(d,'privacy_evidence'),'mutu_consent_at':fields.Datetime.now()})
            elif not partner.mutu_consent_at: partner.write({'mutu_consent_evidence':text(d,'privacy_evidence'),'mutu_consent_at':fields.Datetime.now()})
            o=self.model('order').create({'name':text(d,'code'),'product':text(d,'product'),'customer_id':partner.id,'admin_id':self.user.id,'kind':d['kind'],'limit':int(d['limit']),'ownership_terms':str(d.get('ownership_terms') or '')}); self.model('brief').create({'order_id':o.id}); self.audit(o,'Pesanan terdaftar'); return o.id
        if op=='preferences':
            color=str(d.get('accent') or '').strip(); require(not color or re.fullmatch(r'#[0-9A-Fa-f]{6}',color),'Warna tidak valid.'); self.user.sudo().write({'mutu_accent':color or False}); return True
        if op=='settings':
            require(self.has('admin','portal_owner')); limit=int(d['default_limit']); require(0<=limit<=100,'Batas revisi 0–100.'); config=request.env['ir.config_parameter'].sudo(); config.set_param('mutu_design.default_limit',str(limit)); config.set_param('mutu_design.brief_hint',str(d.get('brief_hint') or '')[:1000]); config.set_param('mutu_design.notification_prefix',str(d.get('notification_prefix') or '')[:100]); self.audit(None,'Konfigurasi portal diperbarui'); return True
        if op=='read_notifications': self.model('notification').search([('user_id','=',self.user.id)]).write({'read':True}); return True
        if op in ('invite','internal','access'): return self.account(d)
        o=self.order(d['id']); o._lock(); o=self.order(o.id)
        before=self.snapshot(o)
        b=o.brief_ids[:1]; a=o.assignment_ids[:1]; v=o._latest()
        customer=self.has('customer') and o.customer_id==self.user.partner_id
        designer=self.has('designer') and a.designer_id.id==self.user.id
        require(o.state!='approved' or op in ('external','feedback'),'Desain telah disetujui.')
        if op=='terms':
            require((customer and self.user.sudo().mutu_privacy_at or self.has('admin')) and not o.terms); evidence=text(d,'evidence') if self.has('admin') and not customer else 'Persetujuan melalui portal'; require(o.kind!='B2B' or o.ownership_terms,'Ketentuan kepemilikan desain B2B wajib dicatat.'); o.write({'terms':True,'terms_at':fields.Datetime.now(),'terms_evidence':evidence})
        elif op=='brief':
            require(customer and b.state in ('draft','incomplete','submitted')); require(self.user.sudo().mutu_privacy_at,'Persetujuan privasi diperlukan.')
            require(int(d['quantity'])>0,'Jumlah harus positif.'); require(fields.Date.to_date(d['due']),'Tenggat wajib diisi.'); b.write({'description':text(d,'description'),'dimensions':text(d,'dimensions'),'due':d['due'],'quantity':int(d['quantity']),'product_type':text(d,'product_type'),'state':'submitted'}); f=file_value('file',True)
            if f: self.model('reference').create(dict(f,brief_id=b.id))
            require(self.model('reference').search_count([('brief_id','=',b.id)]),'Referensi desain wajib tersedia.')
            self.notify(o,'Brief diajukan '+o.name)
        elif op=='check':
            require(self.has('admin') and b.state=='submitted'); require(d['result'] in ('complete','incomplete')); b.write({'state':d['result'],'note':text(d,'note')}); self.transition(o,'queue' if b.state=='complete' else 'brief')
        elif op=='assign':
            require(self.has('manager') and b.state=='complete' and o.terms and o.state in ('queue','work','revision','review','pending')); require(fields.Date.to_date(d['target']),'Target wajib diisi.'); require(d['priority'] in ('low','normal','high'))
            u=request.env['res.users'].sudo().browse(int(d['designer'])).exists(); require(u and u.active and u.mutu_state=='active' and u.has_group('mutu_design.group_designer'))
            vals={'designer_id':u.id,'priority':d['priority'],'target':d['target'],'assigned_at':fields.Datetime.now()}
            if a: a.write(vals)
            else: self.model('assignment').create(dict(vals,order_id=o.id))
            self.notify(o,'Penugasan '+o.name)
        elif op=='status':
            require(can_update_status(o.state,d['state'],designer,o.terms,bool(v)),'Perpindahan status tidak valid atau tidak berwenang.')
            if not a.started_at: a.started_at=fields.Datetime.now()
            self.transition(o,d['state'])
        elif op=='upload':
            require(designer and o.terms and b.state=='complete' and o.state in ('work','revision') and a.started_at)
            r=self.model('round').search([('version_id','=',v.id)],limit=1) if v else self.model('round')
            require(not v or r.state=='active','Tidak ada putaran revisi aktif.')
            f=file_value('file'); p=file_value('preview',True,{'jpg','jpeg','png','pdf'})
            if not p and f['name'].rsplit('.',1)[-1].lower() in ('jpg','jpeg','png','pdf'): p=f
            require(p,'Unggah pratinjau JPG, PNG atau PDF untuk berkas 3D.')
            self.model('version').create(dict(f,order_id=o.id,designer_id=self.user.id,number=(v.number or 0)+1,note=text(d,'note'),preview_name=p['name'],preview=p['data']))
            if r: r.write({'state':'done','closed_at':fields.Datetime.now()})
            self.transition(o,'review'); self.notify(o,'Versi desain V'+str((v.number or 0)+1)+' tersedia untuk '+o.name)
        elif op=='feedback':
            selected=self.model('version').browse(int(d['version'])).exists(); require(customer and selected and selected.order_id==o); self.feedback(o,selected,d)
        elif op=='decision':
            require(self.has('admin') and v); r=self.model('round').search([('version_id','=',v.id),('state','=','pending')],limit=1); require(r)
            require(d['decision'] in ('accept','deny')); accepted=d['decision']=='accept'; extra=int(d.get('extra',1)) if accepted else 0; require(not accepted or extra>0,'Jumlah tambahan harus positif.'); r.write({'state':'active' if accepted else 'denied','decision':text(d,'reason'),'decision_by':self.user.id,'extra':extra,'accepted_at':fields.Datetime.now() if accepted else False});
            if accepted: o.limit+=extra
            self.transition(o,'revision' if accepted else 'review')
        elif op=='approve':
            require(customer and v and v.id==int(d['version']) and o.state=='review' and o.terms); require(not self.model('round').search_count([('version_id.order_id','=',o.id),('state','in',['active','pending'])])); now=fields.Datetime.now(); v.write({'approved_by':self.user.id,'approved_at':now}); o.approved_at=now; self.transition(o,'approved'); self.notify(o,'Persetujuan pelanggan untuk versi V'+str(v.number)+' · '+o.name)
        elif op=='external':
            require(self.has('admin')); vid=int(d.get('version') or 0); version=self.model('version').browse(vid).exists() if vid else self.model('version'); require(not vid or (version and version.order_id==o)); kind=d['kind']; require(kind in ('brief','comment','revision'))
            comm=self.model('communication').create({'order_id':o.id,'version_id':version.id or False,'channel':text(d,'channel'),'kind':kind,'text':text(d,'text'),'received_at':fields.Datetime.to_datetime(d['received'].replace('T',' ')+':00' if len(d['received'])==16 else d['received'])-timedelta(hours=7),'author_id':self.user.id})
            if kind=='revision' or (kind=='comment' and version): require(version); self.feedback(o,version,d,'Eksternal')
            self.audit(o,'Komunikasi eksternal',after=json.dumps({'id':comm.id,'channel':comm.channel,'text':comm.text,'version':version.id or False,'received_at':str(comm.received_at)},ensure_ascii=False))
        else: raise ValidationError('Operasi tidak dikenal.')
        self.audit(o,op,before,self.snapshot(o)); return True
    def account(self,d):
        op=d['op']; users=request.env['res.users'].sudo().with_context(active_test=False); groups={r:request.env.ref('mutu_design.group_'+r).id for r in ROLES}
        if op=='invite':
            require(self.has('admin')); o=self.order(d['id']); email=o.customer_id.email; require(email,'Email pelanggan belum tersedia.'); existing=users.search([('login','=',email)],limit=1); require(not existing or (existing.partner_id==o.customer_id and existing.mutu_state=='pending' and existing.has_group('mutu_design.group_customer')),'Akun sudah terdaftar.'); token=secrets.token_urlsafe(32)
            u=existing or users.with_context(no_reset_password=True).create({'name':o.customer_id.name,'login':email,'partner_id':o.customer_id.id,'groups_id':[(6,0,[groups['customer'],request.env.ref('base.group_portal').id])],'password':secrets.token_urlsafe(40),'mutu_state':'pending','mutu_token_hash':hashlib.sha256(token.encode()).hexdigest(),'mutu_token_expires':fields.Datetime.now()+timedelta(hours=24)})
            if existing: u.write({'mutu_token_hash':hashlib.sha256(token.encode()).hexdigest(),'mutu_token_expires':fields.Datetime.now()+timedelta(hours=24)})
            config=request.env['ir.config_parameter'].sudo(); base_url=config.get_param('web.base.url','http://localhost:8069').rstrip('/'); origin=request.httprequest.host_url.rstrip('/')
            if not config.get_param('web.base.url.freeze') and re.fullmatch(r'https?://(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?',base_url) and re.fullmatch(r'https?://(?:localhost|127\.0\.0\.1|\[::1\])(?::\d+)?',origin): base_url=origin
            url=base_url+'/mutu/activate?token='+quote(token)
            request.env['mail.mail'].sudo().create({'subject':'Aktivasi akun MUTU','body_html':'<p>Aktifkan akun melalui tautan berikut:</p><p><a href="'+html.escape(url,quote=True)+'">Aktifkan akun MUTU</a></p>','email_to':email})
            self.audit(o,'Undangan akun',before='pending' if existing else 'Belum terdaftar',after='Menunggu Aktivasi · '+email); return {'url':url}
        require(self.has('portal_owner')); approval=text(d,'approval')
        if op=='internal':
            r=d['role']; require(r in groups and r!='customer'); password=text(d,'password'); require(password_valid(password),'Kata sandi minimal 8 karakter, huruf dan angka.'); email=text(d,'email').lower(); u=users.with_context(no_reset_password=True).create({'name':text(d,'name'),'login':email,'email':email,'password':password,'groups_id':[(6,0,[groups[r],request.env.ref('base.group_portal').id])],'mutu_state':'active'}); self.audit(None,'Akun internal dibuat',before='Belum terdaftar',after='Aktif · '+email+' · '+r+' · '+approval); return True
        u=users.browse(int(d['user'])).exists(); require(u and u.id!=self.user.id and u.id not in (1,2) and not u.has_group('base.group_system') and any(g in u.groups_id.ids for g in groups.values())); before=json.dumps({'groups':u.groups_id.ids,'state':u.mutu_state}); action=d['action']; require(action in ('grant','change','revoke'))
        if action=='revoke': u.write({'mutu_state':'revoked','active':False,'mutu_token_hash':False,'mutu_token_expires':False})
        else:
            r=d['role']; require(r in groups); is_customer=groups['customer'] in u.groups_id.ids; require((r=='customer')==is_customer,'Kategori akun tidak dapat diubah.'); require(u.mutu_state!='pending','Aktivasi pelanggan belum selesai.'); u.write({'groups_id':[(6,0,[groups[r],request.env.ref('base.group_portal').id])],'mutu_state':'active','active':True})
        self.audit(None,'Perubahan akses '+u.login,before,str(u.groups_id.ids)+' '+u.mutu_state+' '+approval); return True

class Live(http.Controller):
    @http.route('/mutu/login',type='http',auth='public',methods=['GET','POST'],csrf=True)
    def login(self,login='',password='',**kw):
        import html
        error=''
        if request.httprequest.method=='POST':
            try:
                uid=request.session.authenticate(request.db,login,password)
                if not uid: raise AccessDenied()
                request.session['mutu_last_seen']=__import__('time').time()
                return request.redirect('/mutu')
            except AccessDenied:
                error='Masuk ditolak. Periksa kredensial, aktivasi atau hak akses; setelah lima kali gagal, tunggu 15 menit.'
        return request.make_response('<!doctype html><html lang="id"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/mutu_design/static/src/style.css"><main><div class="auth"><div class="authbrand"><img src="/mutu_design/static/src/logo.png" alt="MUTU"><h1>Portal desain MUTU</h1><p>Kirim brief, tinjau versi desain, dan sampaikan revisi.</p></div><form class="authform" method="post"><h1>Masuk ke sistem</h1><p role="alert">'+html.escape(error)+'</p><input type="hidden" name="csrf_token" value="'+request.csrf_token()+'"><label class="field">Email / username<input name="login" autocomplete="username" required></label><label class="field">Kata sandi<input name="password" type="password" autocomplete="current-password" required></label><button class="primary">Masuk</button><p>Aktivasi akun pelanggan melalui tautan undangan Admin.</p></form></div></main></html>',headers=[('Content-Type','text/html; charset=utf-8'),('Cache-Control','no-store')])
    @http.route('/mutu',type='http',auth='user',methods=['GET'])
    def home(self):
        try: Service()
        except AccessError: return request.make_response('<!doctype html><html lang="id"><meta charset="utf-8"><link rel="stylesheet" href="/mutu_design/static/src/style.css"><main><h1>Akses ditolak</h1><p>Hubungi penanggung jawab portal untuk mendapatkan hak akses.</p><a href="/mutu/login">Masuk dengan akun MUTU</a> · <a href="/web/session/logout?redirect=/mutu/login">Keluar</a></main></html>',status=403,headers=[('Content-Type','text/html; charset=utf-8')])
        path=Path(__file__).resolve().parents[1]/'static/src/live.html'
        return request.make_response(path.read_text().replace('__CSRF__',request.csrf_token()),headers=[('Content-Type','text/html; charset=utf-8'),('Cache-Control','no-store')])
    @http.route('/mutu/api',type='http',auth='user',methods=['POST'],csrf=True,max_content_length=210 * 1024 * 1024)
    def api(self,**kw):
        try:
            with request.env.cr.savepoint():
                s=Service(); d=json.loads(kw.get('payload','{}')); result=s.read(d) if d.get('op') in ('bootstrap','detail','accounts','communications','report','account_logs') else s.mutate(d)
            return request.make_json_response({'result':result})
        except AccessError as e: return request.make_json_response({'error':str(e)},status=403)
        except (UserError,ValidationError,ValueError,KeyError,TypeError) as e: return request.make_json_response({'error':str(e)},status=400)
        except IntegrityError: return request.make_json_response({'error':'Data ganda atau melanggar batasan data.'},status=400)
    @http.route('/mutu/export',type='http',auth='user',methods=['GET'])
    def export(self,format='csv'):
        s=Service(); require(s.has('admin','manager','designer','customer')); require(format in ('csv','xlsx'))
        rows=[['Kode','Produk','Pelanggan','Status','Desainer','Target','Batas revisi','Revisi terpakai','Versi','Nama berkas','Persetujuan']]
        for o in s.model('order').search(s.domain()):
            d=s.serialize(o)
            versions=o.version_ids or [None]
            for v in versions:
                rows.append([d['code'],d['product'],d['customer'],d['status'],d['designer'],d['target'],d['limit'],d['used'],v.number if v else '',v.name if v else '',str(v.approved_at or '') if v else ''])
        if format=='xlsx':
            import xlsxwriter
            stream=io.BytesIO(); book=xlsxwriter.Workbook(stream,{'in_memory':True,'strings_to_formulas':False,'strings_to_urls':False}); sheet=book.add_worksheet('Pesanan');
            for i,row in enumerate(rows): sheet.write_row(i,0,row)
            book.close(); data=stream.getvalue(); mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        else:
            stream=io.StringIO(); writer=csv.writer(stream)
            def safe(v): return "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','\t','\r')) else v
            writer.writerows([[safe(v) for v in row] for row in rows]); data=stream.getvalue().encode('utf-8-sig'); mime='text/csv; charset=utf-8'
        s.audit(None,'Ekspor data pesanan',after=format)
        return request.make_response(data,headers=[('Content-Type',mime),('Content-Disposition',f'attachment; filename="mutu-pesanan.{format}"'),('Cache-Control','no-store')])
    @http.route('/mutu/poll',type='http',auth='user',methods=['GET'])
    def poll(self,id=None):
        s=Service(); result=s.read({'op':'bootstrap'}); selected=s.read({'op':'detail','id':id}) if id else None
        return request.make_json_response({'result':result,'detail':selected},headers=[('Cache-Control','no-store')])
    @http.route('/mutu/file/<string:kind>/<int:rid>',type='http',auth='user',methods=['GET'])
    def download(self,kind,rid,expires=0,signature=''):
        s=Service(); require(kind in ('reference','version','preview')); s.verify_url(kind,rid,expires,signature); rec=s.model('reference' if kind=='reference' else 'version').browse(rid).exists(); require(rec); s.order(rec.brief_id.order_id.id if kind=='reference' else rec.order_id.id); name=rec.preview_name if kind=='preview' else rec.name; data=rec.preview if kind=='preview' else rec.data; require(data); s.audit(s.order(rec.brief_id.order_id.id if kind=='reference' else rec.order_id.id),'Unduh berkas',after=name); return request.make_response(base64.b64decode(data),headers=[('Content-Type','application/octet-stream'),('Content-Disposition',"attachment; filename*=UTF-8''"+quote(name)),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff')])
    @http.route('/mutu/image/<int:rid>',type='http',auth='user',methods=['GET'])
    def image(self,rid,expires=0,signature=''):
        s=Service(); s.verify_url('image',rid,expires,signature); v=s.model('version').browse(rid).exists(); require(v); s.order(v.order_id.id); data=base64.b64decode(v.preview or b'')
        mime='image/png' if data.startswith(b'\x89PNG\r\n\x1a\n') else 'image/jpeg' if data.startswith(b'\xff\xd8\xff') else 'application/pdf' if data.startswith(b'%PDF-') else None
        require(mime,'Pratinjau gambar tidak tersedia.'); return request.make_response(data,headers=[('Content-Type',mime),('Content-Disposition','inline'),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff')])
    @http.route('/mutu/activate',type='http',auth='public',methods=['GET','POST'],csrf=True)
    def activate(self,token='',password='',confirm='',**kw):
        import html
        error=''
        if request.httprequest.method=='POST':
            u=request.env['res.users'].sudo().search([('mutu_token_hash','=',hashlib.sha256(token.encode()).hexdigest()),('mutu_state','=','pending'),('mutu_token_expires','>',fields.Datetime.now())],limit=1)
            if u:
                request.env.cr.execute('SELECT id FROM res_users WHERE id=%s FOR UPDATE',[u.id]); u.invalidate_recordset()
                if u.mutu_state!='pending' or not u.mutu_token_expires or u.mutu_token_expires<=fields.Datetime.now() or u.mutu_token_hash!=hashlib.sha256(token.encode()).hexdigest(): u=request.env['res.users']
            if not u: error='Undangan tidak valid atau kedaluwarsa.'
            elif password!=confirm or not password_valid(password) or kw.get('privacy')!='yes': error='Setujui kebijakan privasi dan isi kata sandi yang sama, minimal 8 karakter, huruf dan angka.'
            else:
                u.write({'password':password,'mutu_state':'active','mutu_token_hash':False,'mutu_token_expires':False,'mutu_privacy_at':fields.Datetime.now()}); u.partner_id.write({'mutu_consent_at':fields.Datetime.now(),'mutu_consent_evidence':'Persetujuan aktivasi portal'}); request.env['mutu.audit'].sudo().create({'actor_id':u.id,'action':'Aktivasi akun','before':'pending','after':'active'}); return request.redirect('/mutu/login')
        return request.make_response('<!doctype html><html lang="id"><meta charset="utf-8"><link rel="stylesheet" href="/mutu_design/static/src/style.css"><main><div class="auth"><div class="authbrand"><img src="/mutu_design/static/src/logo.png"><h1>Portal desain MUTU</h1></div><form class="authform" method="post"><h1>Aktivasi akun</h1><p>'+html.escape(error)+'</p><input type="hidden" name="csrf_token" value="'+request.csrf_token()+'"><input type="hidden" name="token" value="'+html.escape(token,quote=True)+'"><label class="field">Kata sandi<input type="password" name="password" required></label><label class="field">Konfirmasi<input type="password" name="confirm" required></label><p>Data identitas, kontak, dan pesanan digunakan untuk pengelolaan desain dan akses sesuai peran. Hubungi Admin untuk permintaan terkait data pribadi.</p><label><input type="checkbox" name="privacy" value="yes" required> Saya menyetujui pemrosesan data untuk portal desain MUTU.</label><p><button class="primary">Aktifkan akun</button></p></form></div></main></html>',headers=[('Content-Type','text/html; charset=utf-8'),('Cache-Control','no-store'),('Referrer-Policy','no-referrer')])