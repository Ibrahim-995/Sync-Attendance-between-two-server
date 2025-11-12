{
    "name": "Attendance Remote Sync",
    "version": "1.0.0",
    "summary": "Sync hr.attendance creations to a remote Odoo server via XML-RPC",
    "description": "When an attendance is created locally, this module will create the same attendance in a remote Odoo server database using xml-rpc and employee_id field.",
    "category": "Human Resources",
    "author": "Ibrahim Khalil Ullah",
    "license": "LGPL-3",
    "depends": ["base", "hr", "hr_attendance"],
    "data": ["views/res_config_settings_views.xml"],
    "installable": True,
    "application": False,
    "auto_install": False
}
