import logging
import xmlrpc.client
from odoo import models, api, fields

_logger = logging.getLogger(__name__)


class HrAttendance(models.Model):
    _inherit = "hr.attendance"

    remote_attendance_id = fields.Integer("Remote Attendance ID", readonly=True, copy=False)

    # --------------- Helpers ----------------
    def _get_remote_config(self):
        """Read connection parameters."""
        params = self.env['ir.config_parameter'].sudo()
        host = params.get_param('ik_attendance_remote_sync.remote_host')
        db = params.get_param('ik_attendance_remote_sync.remote_db')
        user = params.get_param('ik_attendance_remote_sync.remote_user')
        password = params.get_param('ik_attendance_remote_sync.remote_password')
        if not (host and db and user and password):
            return None
        return {'host': host.rstrip('/'), 'db': db, 'user': user, 'password': password}

    def _remote_connect(self, config):
        """Return (uid, models_proxy)"""
        try:
            common = xmlrpc.client.ServerProxy(f"{config['host']}/xmlrpc/2/common")
            uid = common.authenticate(config['db'], config['user'], config['password'], {})
            if not uid:
                _logger.error("Remote sync: authentication failed to %s", config['host'])
                return None, None
            models_proxy = xmlrpc.client.ServerProxy(f"{config['host']}/xmlrpc/2/object")
            return uid, models_proxy
        except Exception as e:
            _logger.exception("Remote sync connection failed: %s", e)
            return None, None

    def _find_remote_employee(self, models_proxy, config, uid, barcode):
        """Find remote employee ID by barcode."""
        res = models_proxy.execute_kw(
            config['db'], uid, config['password'],
            'hr.employee', 'search_read',
            [[['barcode', '=', barcode]]],
            {'fields': ['id'], 'limit': 1}
        )
        return res[0]['id'] if res else False

    # --------------- Core CRUD overrides ----------------
    @api.model
    def create(self, vals):
        rec = super().create(vals)
        rec._sync_remote_create()
        return rec

    def write(self, vals):
        result = super().write(vals)
        for rec in self:
            rec._sync_remote_write(vals)
        return result

    def unlink(self):
        for rec in self:
            rec._sync_remote_unlink()
        return super().unlink()

    # --------------- Sync methods ----------------
    def _sync_remote_create(self):
        config = self._get_remote_config()
        if not config:
            return
        for rec in self:
            emp = rec.employee_id
            if not emp or not emp.barcode:
                continue
            uid, models_proxy = self._remote_connect(config)
            if not uid:
                continue
            remote_emp_id = self._find_remote_employee(models_proxy, config, uid, emp.barcode)
            if not remote_emp_id:
                _logger.warning("No remote employee for barcode %s", emp.barcode)
                continue
            vals = {
                'employee_id': remote_emp_id,
                'check_in': rec.check_in,
                'check_out': rec.check_out or False,
            }
            try:
                remote_id = models_proxy.execute_kw(
                    config['db'], uid, config['password'],
                    'hr.attendance', 'create', [vals]
                )
                rec.sudo().write({'remote_attendance_id': remote_id})
                _logger.info("Remote attendance created id=%s for local id=%s", remote_id, rec.id)
            except Exception as e:
                _logger.exception("Remote create failed: %s", e)

    def _sync_remote_write(self, vals):
        config = self._get_remote_config()
        if not config:
            return
        for rec in self:
            if not rec.remote_attendance_id:
                # Possibly newly created manually on remote, try to find
                continue
            uid, models_proxy = self._remote_connect(config)
            if not uid:
                continue
            try:
                upd_vals = {}
                for field_name in ['check_in', 'check_out']:
                    if field_name in vals:
                        upd_vals[field_name] = rec[field_name]
                if upd_vals:
                    models_proxy.execute_kw(
                        config['db'], uid, config['password'],
                        'hr.attendance', 'write',
                        [[rec.remote_attendance_id], upd_vals]
                    )
                    _logger.info("Remote attendance updated id=%s", rec.remote_attendance_id)
            except Exception as e:
                _logger.exception("Remote update failed: %s", e)

    def _sync_remote_unlink(self):
        config = self._get_remote_config()
        if not config:
            return
        for rec in self:
            if not rec.remote_attendance_id:
                continue
            uid, models_proxy = self._remote_connect(config)
            if not uid:
                continue
            try:
                models_proxy.execute_kw(
                    config['db'], uid, config['password'],
                    'hr.attendance', 'unlink',
                    [[rec.remote_attendance_id]]
                )
                _logger.info("Remote attendance deleted id=%s", rec.remote_attendance_id)
            except Exception as e:
                _logger.exception("Remote delete failed: %s", e)
