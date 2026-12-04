"""MUTU account security for Odoo 17 (native credential verification)."""
import re
import time
from datetime import timedelta
from odoo import api, fields, models, SUPERUSER_ID, http
from odoo.exceptions import AccessDenied, ValidationError
from odoo.http import request

ROLE_KEYS = ('admin','customer','designer','manager','ceo','cfo','portal_owner')

def password_valid(value):
    return isinstance(value,str) and len(value)>=8 and bool(re.search(r'[A-Za-z]',value)) and bool(re.search(r'[0-9]',value))

class Users(models.Model):
    _inherit='res.users'
    mutu_failures=fields.Integer(default=0, groups='base.group_system', copy=False)
    mutu_locked_until=fields.Datetime(groups='base.group_system', copy=False)
    mutu_accent=fields.Char(groups='base.group_system',copy=False)
    mutu_privacy_at=fields.Datetime(groups='base.group_system', copy=False)
    def _mutu_account(self):
        self.ensure_one()
        return any(self.has_group('mutu_design.group_'+key) for key in ROLE_KEYS)
    @classmethod
    def _login(cls, db, login, password, user_agent_env):
        # Lock attempts per login without holding a res_users row lock across
        # the native authentication transaction. Read/write counters with a
        # fresh snapshot after the advisory lock is acquired.
        with cls.pool.cursor() as lock_cr:
            lock_cr.execute('SELECT pg_advisory_xact_lock(774231,hashtext(%s))',[login or ''])
            with cls.pool.cursor() as cr:
                env=api.Environment(cr,SUPERUSER_ID,{})
                u=env['res.users'].with_context(active_test=False).search([('login','=',login)],limit=1)
                tracked=bool(u and u._mutu_account())
                uid=u.id if tracked else None
                if tracked and (not u.active or u.mutu_state!='active' or (u.mutu_locked_until and u.mutu_locked_until>fields.Datetime.now())):
                    raise AccessDenied()
            try:
                result=super()._login(db,login,password,user_agent_env)
            except AccessDenied:
                if tracked:
                    with cls.pool.cursor() as cr:
                        env=api.Environment(cr,SUPERUSER_ID,{}); u=env['res.users'].browse(uid)
                        n=(0 if u.mutu_locked_until else u.mutu_failures)+1
                        vals={'mutu_failures':n,'mutu_locked_until':False}
                        if n>=5: vals.update(mutu_failures=0,mutu_locked_until=fields.Datetime.now()+timedelta(minutes=15))
                        u.write(vals)
                        env['mutu.audit'].create({'actor_id':uid,'action':'Autentikasi ditolak','after':'Terkunci 15 menit' if vals['mutu_locked_until'] else 'Kredensial tidak valid'})
                raise
            if tracked:
                with cls.pool.cursor() as cr:
                    env=api.Environment(cr,SUPERUSER_ID,{}); u=env['res.users'].browse(uid)
                    if u.mutu_failures or u.mutu_locked_until: u.write({'mutu_failures':0,'mutu_locked_until':False})
                    env['mutu.audit'].create({'actor_id':uid,'action':'Autentikasi berhasil'})
            return result
    def _change_password(self,new_passwd):
        if len(self)==1 and self._mutu_account() and not password_valid(new_passwd):
            raise ValidationError('Kata sandi minimal 8 karakter, mengandung huruf dan angka.')
        return super()._change_password(new_passwd)

class IrHttp(models.AbstractModel):
    _inherit='ir.http'
    @classmethod
    def _authenticate(cls,endpoint):
        super()._authenticate(endpoint)
        if request.session.uid and endpoint.routing.get('auth')!='none':
            user=request.env['res.users'].sudo().browse(request.session.uid)
            if not user._mutu_account(): return
            last=request.session.get('mutu_last_seen')
            now=time.time()
            if user.mutu_state!='active' or (last and now-last>=1800):
                # HTTP error handling must see the connected session to rotate its cookie.
                if endpoint.routing.get('type')=='json':
                    request.session.logout(keep_db=True)
                    http.root.session_store.rotate(request.session,request.env)
                raise http.SessionExpiredException('Sesi MUTU berakhir.')
            # No background polling in the live client; explicit requests renew inactivity.
            if request.httprequest.path!='/mutu/poll':
                request.session['mutu_last_seen']=now
    @classmethod
    def _handle_error(cls,exception):
        if isinstance(exception,http.SessionExpiredException) and isinstance(request.dispatcher,http.HttpDispatcher):
            session=request.session; was_connected=session.uid is not None or session.should_rotate
            session.logout(keep_db=True)
            path=request.httprequest.path
            response=request.redirect('/mutu/login') if path=='/mutu' or path.startswith('/mutu/') else request.redirect_query('/web/login',{'redirect':request.httprequest.full_path})
            if was_connected:
                http.root.session_store.rotate(session,request.env)
                response.set_cookie('session_id',session.sid,max_age=http.get_session_max_inactivity(request.env),httponly=True)
            return response
        return super()._handle_error(exception)
