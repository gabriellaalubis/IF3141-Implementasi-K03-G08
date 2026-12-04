from odoo import api, fields, models
from odoo.exceptions import ValidationError

STATES = [('brief','Menunggu Brief'),('queue','Menunggu Penugasan'),('work','Desain Dikerjakan'),('review','Menunggu Tinjauan Pelanggan'),('revision','Revisi Diminta'),('pending','Menunggu Persetujuan Tambahan'),('approved','Desain Disetujui')]

class Order(models.Model):
    _name = 'mutu.order'
    _description = 'Pesanan desain'
    name = fields.Char(required=True, index=True)
    product = fields.Char(required=True)
    customer_id = fields.Many2one('res.partner', required=True, ondelete='restrict', index=True)
    admin_id = fields.Many2one('res.users', ondelete='restrict')
    kind = fields.Selection([('B2B','B2B'),('B2C','B2C')], required=True, default='B2C')
    state = fields.Selection(STATES, default='brief', required=True)
    limit = fields.Integer(default=2, required=True)
    terms = fields.Boolean()
    terms_at = fields.Datetime()
    terms_evidence = fields.Text()
    ownership_terms = fields.Text()
    registered_at = fields.Datetime(default=fields.Datetime.now, required=True, index=True)
    status_at = fields.Datetime(default=fields.Datetime.now)
    approved_at = fields.Datetime()
    brief_ids = fields.One2many('mutu.brief','order_id')
    assignment_ids = fields.One2many('mutu.assignment','order_id')
    version_ids = fields.One2many('mutu.version','order_id')
    _sql_constraints = [('code_unique','unique(name)','Kode pesanan harus unik.'),('limit_nonnegative','check("limit" >= 0)','Batas revisi tidak boleh negatif.')]
    def _lock(self):
        self.ensure_one()
        self.env.cr.execute('SELECT id FROM mutu_order WHERE id = %s FOR UPDATE', [self.id])
        self.env.invalidate_all()
    def _used(self):
        return self.env['mutu.round'].search_count([('version_id.order_id','=',self.id),('state','in',['active','done'])])
    def _latest(self):
        return self.env['mutu.version'].search([('order_id','=',self.id)], order='number desc', limit=1)

class Brief(models.Model):
    _name = 'mutu.brief'
    _description = 'Brief desain'
    order_id = fields.Many2one('mutu.order', required=True, ondelete='cascade', index=True)
    description = fields.Text()
    dimensions = fields.Char()
    due = fields.Date()
    quantity = fields.Integer(default=1)
    product_type = fields.Char()
    state = fields.Selection([('draft','Belum Diajukan'),('submitted','Diajukan'),('incomplete','Brief Belum Lengkap'),('complete','Lengkap')], default='draft', required=True)
    note = fields.Text()
    _sql_constraints = [('one_brief','unique(order_id)','Satu brief per pesanan.'),('positive_qty','check(quantity > 0)','Jumlah harus positif.')]

class Reference(models.Model):
    _name = 'mutu.reference'
    _description = 'Berkas referensi brief'
    brief_id = fields.Many2one('mutu.brief', required=True, ondelete='cascade')
    name = fields.Char(required=True)
    data = fields.Binary(required=True, attachment=True)

class Assignment(models.Model):
    _name = 'mutu.assignment'
    _description = 'Kanban antrean desain'
    order_id = fields.Many2one('mutu.order', required=True, ondelete='cascade', index=True)
    designer_id = fields.Many2one('res.users', required=True, ondelete='restrict')
    priority = fields.Selection([('low','Rendah'),('normal','Normal'),('high','Tinggi')], default='normal', required=True)
    target = fields.Date(required=True)
    started_at = fields.Datetime()
    assigned_at = fields.Datetime(default=fields.Datetime.now, required=True)
    _sql_constraints = [('one_assignment','unique(order_id)','Satu antrean aktif per pesanan.')]

class Version(models.Model):
    _name = 'mutu.version'
    _description = 'Versi desain'
    order_id = fields.Many2one('mutu.order', required=True, ondelete='cascade', index=True)
    designer_id = fields.Many2one('res.users', required=True, ondelete='restrict')
    number = fields.Integer(required=True)
    name = fields.Char(required=True)
    data = fields.Binary(required=True, attachment=True)
    preview_name = fields.Char()
    preview = fields.Binary(attachment=True)
    note = fields.Text(required=True)
    approved_by = fields.Many2one('res.users', ondelete='restrict')
    approved_at = fields.Datetime()
    _sql_constraints = [('unique_version','unique(order_id,number)','Nomor versi sudah digunakan.')]

class Round(models.Model):
    _name = 'mutu.round'
    _description = 'Putaran revisi'
    version_id = fields.Many2one('mutu.version', required=True, ondelete='cascade', index=True)
    state = fields.Selection([('active','Aktif'),('done','Selesai'),('pending','Menunggu Persetujuan Tambahan'),('denied','Ditolak')], required=True)
    decision = fields.Text()
    extra = fields.Integer(default=0)
    decision_by = fields.Many2one('res.users')
    closed_at = fields.Datetime()
    accepted_at = fields.Datetime(index=True)
    _sql_constraints = [('one_round','unique(version_id)','Satu putaran per versi.')]

class Feedback(models.Model):
    _name = 'mutu.feedback'
    _description = 'Masukan desain'
    version_id = fields.Many2one('mutu.version', required=True, ondelete='cascade', index=True)
    author_id = fields.Many2one('res.users', required=True)
    kind = fields.Selection([('comment','Komentar biasa'),('revision','Permintaan revisi')], required=True)
    text = fields.Text(required=True)
    source = fields.Char(default='Portal')

class Communication(models.Model):
    _name = 'mutu.communication'
    _description = 'Komunikasi eksternal'
    order_id = fields.Many2one('mutu.order', required=True, ondelete='cascade')
    version_id = fields.Many2one('mutu.version', ondelete='restrict')
    channel = fields.Char(required=True)
    kind = fields.Char(required=True)
    text = fields.Text(required=True)
    received_at = fields.Datetime(required=True)
    author_id = fields.Many2one('res.users', required=True)

class Audit(models.Model):
    _name = 'mutu.audit'
    _description = 'Riwayat aktivitas'
    order_id = fields.Many2one('mutu.order', ondelete='restrict')
    actor_id = fields.Many2one('res.users', required=True)
    action = fields.Char(required=True)
    before = fields.Text()
    after = fields.Text()

class Notification(models.Model):
    _name = 'mutu.notification'
    _description = 'Notifikasi pengguna'
    user_id = fields.Many2one('res.users', required=True, index=True, ondelete='cascade')
    order_id = fields.Many2one('mutu.order', ondelete='cascade')
    text = fields.Char(required=True)
    read = fields.Boolean(default=False)

class User(models.Model):
    _inherit = 'res.users'
    mutu_state = fields.Selection([('pending','Menunggu Aktivasi'),('active','Aktif'),('revoked','Akses dicabut')], default='active', groups='base.group_system')
    mutu_token_hash = fields.Char(groups='base.group_system', copy=False)
    mutu_token_expires = fields.Datetime(groups='base.group_system', copy=False)


class Partner(models.Model):
    _inherit='res.partner'
    mutu_consent_evidence=fields.Text(groups='base.group_system', copy=False)
    mutu_consent_at=fields.Datetime(groups='base.group_system', copy=False)
