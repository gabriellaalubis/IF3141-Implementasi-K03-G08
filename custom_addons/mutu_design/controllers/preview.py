"""Development-only mockup route; never reads business records or changes permissions."""
from odoo import http
from odoo.http import request


class MutuPreview(http.Controller):
    @http.route('/mutu/preview', type='http', auth='user', methods=['GET'])
    def preview(self):
        if not request.env.user.has_group('mutu_design.group_preview'):
            return request.make_response('Akses ditolak', status=403)
        return request.redirect('/mutu_design/static/src/index.html')
