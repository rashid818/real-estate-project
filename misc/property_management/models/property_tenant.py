from odoo import models, fields, api, _

class PropertyTenant(models.Model):
    _name = 'property.tenant'
    _description = 'Property Tenant'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'
    
    partner_id = fields.Many2one('res.partner', string='Contact', required=True, ondelete='cascade')
    name = fields.Char(string='Name', related='partner_id.name', store=True, readonly=False)
    email = fields.Char(string='Email', related='partner_id.email', readonly=False)
    phone = fields.Char(string='Phone', related='partner_id.phone', readonly=False)
    mobile = fields.Char(string='Mobile', related='partner_id.mobile', readonly=False)
    
    id_type = fields.Selection([
        ('passport', 'Passport'),
        ('driving_license', 'Driving License'),
        ('national_id', 'National ID'),
        ('other', 'Other')
    ], string='ID Type')
    id_number = fields.Char(string='ID Number')
    
    occupation = fields.Char(string='Occupation')
    employer = fields.Char(string='Employer')
    monthly_income = fields.Monetary(string='Monthly Income', currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', string='Currency', 
                                   default=lambda self: self.env.company.currency_id)
    
    emergency_contact = fields.Char(string='Emergency Contact')
    emergency_phone = fields.Char(string='Emergency Phone')
    
    # Relations
    lease_ids = fields.One2many('property.lease', 'tenant_id', string='Leases')
    
    # Computed
    active_lease_count = fields.Integer(string='Active Leases', compute='_compute_lease_counts')
    total_lease_count = fields.Integer(string='Total Leases', compute='_compute_lease_counts')
    
    notes = fields.Text(string='Notes')
    
    @api.depends('lease_ids', 'lease_ids.state')
    def _compute_lease_counts(self):
        for record in self:
            record.active_lease_count = len(record.lease_ids.filtered(lambda l: l.state == 'active'))
            record.total_lease_count = len(record.lease_ids)
    
    def action_view_leases(self):
        return {
            'name': _('Tenant Leases'),
            'type': 'ir.actions.act_window',
            'res_model': 'property.lease',
            'view_mode': 'list,form',
            'domain': [('tenant_id', '=', self.id)],
            'context': {'default_tenant_id': self.id}
        }