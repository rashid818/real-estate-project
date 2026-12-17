from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class Property(models.Model):
    _name = 'property.property'
    _description = 'Property'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'

    name = fields.Char(string='Property Name', required=True, tracking=True)
    code = fields.Char(string='Property Code', required=True, copy=False, tracking=True)
    property_type = fields.Selection([
        ('apartment', 'Apartment'),
        ('house', 'House'),
        ('commercial', 'Commercial'),
        ('land', 'Land'),
        ('other', 'Other')
    ], string='Property Type', required=True, default='apartment', tracking=True)
    
    street = fields.Char(string='Street')
    street2 = fields.Char(string='Street2')
    city = fields.Char(string='City')
    state_id = fields.Many2one('res.country.state', string='State')
    zip = fields.Char(string='ZIP')
    country_id = fields.Many2one('res.country', string='Country')
    
    bedrooms = fields.Integer(string='Bedrooms')
    bathrooms = fields.Integer(string='Bathrooms')
    area = fields.Float(string='Area (sq ft)')
    floor = fields.Integer(string='Floor Number')
    parking_spaces = fields.Integer(string='Parking Spaces')
    
    furnished = fields.Boolean(string='Furnished')
    has_elevator = fields.Boolean(string='Has Elevator')
    has_balcony = fields.Boolean(string='Has Balcony')
    
    owner_id = fields.Many2one('res.partner', string='Owner', tracking=True)
    purchase_date = fields.Date(string='Purchase Date')
    purchase_price = fields.Monetary(string='Purchase Price', currency_field='currency_id')
    current_value = fields.Monetary(string='Current Value', currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', string='Currency', 
                                   default=lambda self: self.env.company.currency_id)
    
    state = fields.Selection([
        ('available', 'Available'),
        ('rented', 'Rented'),
        ('maintenance', 'Under Maintenance'),
        ('sold', 'Sold')
    ], string='Status', default='available', required=True, tracking=True)
    
    description = fields.Text(string='Description')
    notes = fields.Text(string='Internal Notes')
    


    # Relations
    lease_ids = fields.One2many('property.lease', 'property_id', string='Leases')
    maintenance_ids = fields.One2many('property.maintenance', 'property_id', string='Maintenance Requests')
    
    # Computed fields
    active_lease_id = fields.Many2one('property.lease', string='Active Lease', compute='_compute_active_lease', store=True)
    current_tenant_id = fields.Many2one('property.tenant', string='Current Tenant', compute='_compute_active_lease', store=True)
    monthly_rent = fields.Monetary(string='Monthly Rent', compute='_compute_active_lease', store=True, currency_field='currency_id')
    lease_count = fields.Integer(string='Lease Count', compute='_compute_counts')
    maintenance_count = fields.Integer(string='Maintenance Count', compute='_compute_counts')
    
    @api.depends('lease_ids', 'lease_ids.state', 'lease_ids.tenant_id', 'lease_ids.monthly_rent')
    def _compute_active_lease(self):
        for record in self:
            active_lease = record.lease_ids.filtered(lambda l: l.state == 'active')
            if active_lease:
                record.active_lease_id = active_lease[0]
                record.current_tenant_id = active_lease[0].tenant_id
                record.monthly_rent = active_lease[0].monthly_rent
            else:
                record.active_lease_id = False
                record.current_tenant_id = False
                record.monthly_rent = 0.0
    
    def _compute_counts(self):
        for record in self:
            record.lease_count = len(record.lease_ids)
            record.maintenance_count = len(record.maintenance_ids)
    
    @api.constrains('code')
    def _check_code_unique(self):
        for record in self:
            if self.search_count([('code', '=', record.code), ('id', '!=', record.id)]) > 0:
                raise ValidationError(_('Property code must be unique!'))
    
    def action_set_available(self):
        """Return property to available (or rented if an active lease exists)."""
        for record in self:
            active_lease = record.lease_ids.filtered(lambda l: l.state == 'active')
            record.state = 'rented' if active_lease else 'available'

    def action_set_maintenance(self):
        """Put property under maintenance."""
        for record in self:
            if record.state == 'sold':
                raise ValidationError(_('Cannot put a sold property under maintenance!'))
            record.state = 'maintenance'

    def action_set_sold(self):
        """Mark property as sold if it has no active lease."""
        for record in self:
            active_lease = record.lease_ids.filtered(lambda l: l.state == 'active')
            if active_lease:
                raise ValidationError(_('Cannot mark property as sold while it has an active lease!'))
            record.state = 'sold'

    def action_view_leases(self):
        return {
            'name': _('Leases'),
            'type': 'ir.actions.act_window',
            'res_model': 'property.lease',
            'view_mode': 'list,form',
            'domain': [('property_id', '=', self.id)],
            'context': {'default_property_id': self.id}
        }
    
    def action_view_maintenance(self):
        return {
            'name': _('Maintenance Requests'),
            'type': 'ir.actions.act_window',
            'res_model': 'property.maintenance',
            'view_mode': 'list,form',
            'domain': [('property_id', '=', self.id)],
            'context': {'default_property_id': self.id}
        }

    
    



        # access_property_property_user,property_management.property.property,model_property_property,group_property_user,1,0,0,0
        # access_property_property_manager,property_management.property.property,model_property_property,group_property_manager,1,1,1,1
        # access_property_tenant_user,property_management.property.tenant,model_property_tenant,group_property_user,1,0,0,0
        # access_property_tenant_manager,property_management.property.tenant,model_property_tenant,group_property_manager,1,1,1,1
        # access_property_lease_user,property_management.property.lease,model_property_lease,group_property_user,1,0,0,0
        # access_property_lease_manager,property_management.property.lease,model_property_lease,group_property_manager,1,1,1,1
        # access_property_maintenance_user,property_management.property.maintenance,model_property_maintenance,group_property_user,1,1,1,0
        # access_property_maintenance_manager,property_management.property.maintenance,model_property_maintenance,group_property_manager,1,1,1,1
        # access_property_payment_user,property_management.property.payment,model_property_payment,group_property_user,1,0,0,0
        # access_property_payment_manager,property_management.property.payment,model_property_payment,group_property_manager,1,1,1,1
