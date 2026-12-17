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
    affect_property_status = fields.Boolean(
        string='Put Property Under Maintenance',
        default=False,
        tracking=True,
        help='If checked, starting this request sets the property status to Under Maintenance until closed.',
    )

    resolution_notes = fields.Text(string='Resolution Notes')

    # Computed fields
    duration_days = fields.Integer(string='Duration (Days)', compute='_compute_duration', store=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('property.maintenance') or 'New'
        return super().create(vals_list)
    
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
    
    def _restore_property_state(self):
        """Restore property status when maintenance is closed and no other blocking requests remain."""
        self.ensure_one()
        if self.property_id.state != 'maintenance':
            return
        other_open = self.search([
            ('property_id', '=', self.property_id.id),
            ('state', 'in', ['new', 'in_progress']),
            ('affect_property_status', '=', True),
            ('id', '!=', self.id),
        ])
        if not other_open:
            active_lease = self.property_id.sudo().lease_ids.filtered(lambda l: l.state == 'active')
            self.property_id.sudo().state = 'rented' if active_lease else 'available'

    def action_start(self):
        """Start working on the maintenance request"""
        for record in self:
            if record.state != 'new':
                raise ValidationError(_('Only new maintenance requests can be started!'))
            if not record.assigned_to:
                raise ValidationError(_('Please assign someone before starting the work!'))
            record.write({'state': 'in_progress'})
            if record.affect_property_status and record.property_id.state != 'sold':
                record.property_id.sudo().state = 'maintenance'
            record._message_log(body=_('Maintenance work started by %s') % record.assigned_to.name)

    def action_complete(self):
        """Mark maintenance request as completed"""
        for record in self:
            if record.state != 'in_progress':
                raise ValidationError(_('Only in-progress maintenance requests can be completed!'))
            if not record.resolution_notes:
                raise ValidationError(_('Please add resolution notes before completing!'))
            record.write({
                'state': 'completed',
                'completion_date': fields.Datetime.now()
            })
            record._message_log(body=_('Maintenance request completed. Duration: %s days') % record.duration_days)
            record._restore_property_state()

    def action_cancel(self):
        """Cancel maintenance request"""
        for record in self:
            if record.state in ('completed', 'cancelled'):
                raise ValidationError(_('Cannot cancel a completed or already cancelled maintenance request!'))
            record.write({'state': 'cancelled'})
            record._message_log(body=_('Maintenance request cancelled'))
            record._restore_property_state()

    @api.model
    def _cron_check_urgent_maintenance(self):
        """Cron job to notify about urgent unassigned maintenance requests"""
        urgent_unassigned = self.search([
            ('priority', '=', 'urgent'),
            ('state', '=', 'new'),
            ('assigned_to', '=', False)
        ])
        warning_type = self.env.ref('mail.mail_activity_data_warning', raise_if_not_found=False)
        summary_text = _('Urgent Maintenance Not Assigned')

        for maintenance in urgent_unassigned:
            existing_activity = maintenance.activity_ids.filtered(
                lambda act: (not warning_type or act.activity_type_id == warning_type)
                and act.summary == summary_text
            )
            if existing_activity:
                continue
            maintenance.activity_schedule(
                'mail.mail_activity_data_warning',
                user_id=maintenance.create_uid.id or self.env.user.id,
                summary=summary_text,
                note=_('Urgent maintenance request %s for property %s needs immediate attention!') %
                      (maintenance.name, maintenance.property_id.name)
            )