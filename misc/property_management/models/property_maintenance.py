# File: models/property_maintenance.py
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class PropertyMaintenance(models.Model):
    _name = 'property.maintenance'
    _description = 'Property Maintenance Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'request_date desc'
    
    name = fields.Char(string='Request #', required=True, copy=False, readonly=True, default='New')
    property_id = fields.Many2one('property.property', string='Property', required=True, tracking=True)
    tenant_id = fields.Many2one('property.tenant', string='Reported By')
    
    request_date = fields.Datetime(string='Request Date', default=fields.Datetime.now, required=True)
    category = fields.Selection([
        ('plumbing', 'Plumbing'),
        ('electrical', 'Electrical'),
        ('hvac', 'HVAC'),
        ('appliance', 'Appliance'),
        ('structural', 'Structural'),
        ('painting', 'Painting'),
        ('cleaning', 'Cleaning'),
        ('pest_control', 'Pest Control'),
        ('landscaping', 'Landscaping'),
        ('security', 'Security'),
        ('other', 'Other')
    ], string='Category', required=True)
    
    priority = fields.Selection([
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('urgent', 'Urgent')
    ], string='Priority', default='medium', tracking=True, required=True)
    
    description = fields.Text(string='Description', required=True)
    
    assigned_to = fields.Many2one('res.users', string='Assigned To', tracking=True)
    scheduled_date = fields.Datetime(string='Scheduled Date')
    completion_date = fields.Datetime(string='Completion Date', readonly=True)
    
    cost = fields.Monetary(string='Cost', currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', string='Currency', 
                                   default=lambda self: self.env.company.currency_id)
    vendor_id = fields.Many2one('res.partner', string='Vendor/Contractor', 
                                 domain=[('is_company', '=', True)])
    
    state = fields.Selection([
        ('new', 'New'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled')
    ], string='Status', default='new', required=True, tracking=True)
    
    resolution_notes = fields.Text(string='Resolution Notes')
    
    # Computed fields
    duration_days = fields.Integer(string='Duration (Days)', compute='_compute_duration', store=True)
    
    @api.model
    def create(self, vals):
        if vals.get('name', 'New') == 'New':
            vals['name'] = self.env['ir.sequence'].next_by_code('property.maintenance') or 'New'
        return super().create(vals)
    
    @api.depends('request_date', 'completion_date')
    def _compute_duration(self):
        for record in self:
            if record.request_date and record.completion_date:
                delta = record.completion_date - record.request_date
                record.duration_days = delta.days
            else:
                record.duration_days = 0
    
    @api.constrains('cost')
    def _check_cost(self):
        for record in self:
            if record.cost < 0:
                raise ValidationError(_('Cost cannot be negative!'))
    
    def action_start(self):
        """Start working on the maintenance request"""
        for record in self:
            if not record.assigned_to:
                raise ValidationError(_('Please assign someone before starting the work!'))
            record.write({'state': 'in_progress'})
            record.message_post(body=_('Maintenance work started by %s') % record.assigned_to.name)
    
    def action_complete(self):
        """Mark maintenance request as completed"""
        for record in self:
            if not record.resolution_notes:
                raise ValidationError(_('Please add resolution notes before completing!'))
            record.write({
                'state': 'completed',
                'completion_date': fields.Datetime.now()
            })
            record.message_post(body=_('Maintenance request completed. Duration: %s days') % record.duration_days)
            
            # Set property back to available if it was under maintenance
            if record.property_id.state == 'maintenance':
                # Check if there are other open maintenance requests
                other_open = self.search([
                    ('property_id', '=', record.property_id.id),
                    ('state', 'in', ['new', 'in_progress']),
                    ('id', '!=', record.id)
                ])
                if not other_open:
                    # Check if property has active lease
                    active_lease = record.property_id.lease_ids.filtered(lambda l: l.state == 'active')
                    if active_lease:
                        record.property_id.state = 'rented'
                    else:
                        record.property_id.state = 'available'
    
    def action_cancel(self):
        """Cancel maintenance request"""
        self.write({'state': 'cancelled'})
        self.message_post(body=_('Maintenance request cancelled'))
    
    @api.model
    def _cron_check_urgent_maintenance(self):
        """Cron job to notify about urgent unassigned maintenance requests"""
        urgent_unassigned = self.search([
            ('priority', '=', 'urgent'),
            ('state', '=', 'new'),
            ('assigned_to', '=', False)
        ])
        
        for maintenance in urgent_unassigned:
            # Send notification to property manager
            maintenance.activity_schedule(
                'mail.mail_activity_data_warning',
                user_id=self.env.user.id,
                summary=_('Urgent Maintenance Not Assigned'),
                note=_('Urgent maintenance request %s for property %s needs immediate attention!') % 
                      (maintenance.name, maintenance.property_id.name)
            )