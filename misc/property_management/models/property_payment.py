# -*- coding: utf-8 -*-
# File: models/property_payment.py

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from dateutil.relativedelta import relativedelta


class PropertyPayment(models.Model):
    _name = 'property.payment'
    _description = 'Property Payment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'due_date desc'
    
    name = fields.Char(
        string='Payment Reference', 
        required=True, 
        copy=False, 
        readonly=True, 
        default='New'
    )
    lease_id = fields.Many2one(
        'property.lease', 
        string='Lease', 
        required=True, 
        ondelete='cascade', 
        tracking=True
    )
    property_id = fields.Many2one(
        'property.property', 
        string='Property', 
        required=True, 
        tracking=True
    )
    tenant_id = fields.Many2one(
        'property.tenant', 
        string='Tenant', 
        required=True, 
        tracking=True
    )
    
    payment_type = fields.Selection([
        ('rent', 'Rent'),
        ('deposit', 'Security Deposit'),
        ('utility', 'Utility'),
        ('maintenance', 'Maintenance Fee'),
        ('late_fee', 'Late Fee'),
        ('other', 'Other')
    ], string='Payment Type', default='rent', required=True)
    
    amount = fields.Monetary(
        string='Amount', 
        required=True, 
        currency_field='currency_id', 
        tracking=True
    )
    currency_id = fields.Many2one(
        'res.currency', 
        string='Currency', 
        default=lambda self: self.env.company.currency_id
    )
    
    due_date = fields.Date(
        string='Due Date', 
        required=True, 
        tracking=True
    )
    payment_date = fields.Date(
        string='Payment Date', 
        tracking=True
    )
    
    payment_method = fields.Selection([
        ('bank_transfer', 'Bank Transfer'),
        ('cash', 'Cash'),
        ('check', 'Check'),
        ('online', 'Online Payment'),
        ('card', 'Credit/Debit Card')
    ], string='Payment Method')
    
    reference = fields.Char(string='Reference/Transaction ID')
    
    state = fields.Selection([
        ('pending', 'Pending'),
        ('paid', 'Paid'),
        ('overdue', 'Overdue'),
        ('cancelled', 'Cancelled')
    ], string='Status', default='pending', required=True, tracking=True, 
       compute='_compute_state', store=True)
    
    notes = fields.Text(string='Notes')
    
    # Accounting integration
    move_id = fields.Many2one(
        'account.move', 
        string='Journal Entry', 
        readonly=True
    )
    
    # Computed fields
    days_overdue = fields.Integer(
        string='Days Overdue', 
        compute='_compute_days_overdue'
    )
    
    @api.model
    def create(self, vals):
        """Override create to generate sequence"""
        if vals.get('name', 'New') == 'New':
            vals['name'] = self.env['ir.sequence'].next_by_code('property.payment') or 'New'
        return super(PropertyPayment, self).create(vals)
    
    @api.depends('payment_date', 'due_date', 'state')
    def _compute_state(self):
        """Compute payment state based on dates"""
        today = fields.Date.today()
        for record in self:
            # Don't change state if already paid or cancelled
            if record.state in ['paid', 'cancelled']:
                continue
            
            if record.payment_date:
                record.state = 'paid'
            elif record.due_date and record.due_date < today and not record.payment_date:
                record.state = 'overdue'
            else:
                record.state = 'pending'
    
    @api.depends('due_date', 'state')
    def _compute_days_overdue(self):
        """Calculate days overdue"""
        today = fields.Date.today()
        for record in self:
            if record.state == 'overdue' and record.due_date:
                delta = today - record.due_date
                record.days_overdue = delta.days
            else:
                record.days_overdue = 0
    
    @api.constrains('amount')
    def _check_amount(self):
        """Validate payment amount"""
        for record in self:
            if record.amount <= 0:
                raise ValidationError(_('Payment amount must be greater than zero!'))
    
    @api.constrains('payment_date', 'due_date')
    def _check_payment_date(self):
        """Check if payment date is valid"""
        for record in self:
            if record.payment_date and record.due_date and record.payment_date < record.due_date:
                # This is just a warning, not an error - early payment is allowed
                pass
    
    def action_mark_paid(self):
        """Mark payment as paid and create accounting entry if needed"""
        for record in self:
            if record.state == 'paid':
                raise ValidationError(_('This payment is already marked as paid!'))
            
            if not record.payment_method:
                raise ValidationError(_('Please select a payment method before marking as paid!'))
            
            record.write({
                'payment_date': fields.Date.today(),
                'state': 'paid'
            })
            
            # Log message
            record.message_post(
                body=_('Payment marked as paid via %s. Amount: %s %s') % 
                     (dict(record._fields['payment_method'].selection).get(record.payment_method), 
                      record.amount, 
                      record.currency_id.symbol)
            )
            
            # Optional: Create accounting journal entry
            if self.env.user.has_group('account.group_account_user'):
                try:
                    record._create_account_move()
                except Exception as e:
                    # Don't fail if accounting integration fails
                    record.message_post(
                        body=_('Payment recorded but accounting entry failed: %s') % str(e),
                        message_type='comment'
                    )
    
    def action_cancel(self):
        """Cancel payment"""
        for record in self:
            if record.state == 'paid':
                raise ValidationError(_('Cannot cancel a payment that has been marked as paid!'))
            
            record.write({'state': 'cancelled'})
            record.message_post(body=_('Payment cancelled'))
    
    def action_reset_to_draft(self):
        """Reset cancelled payment back to pending"""
        for record in self:
            if record.state != 'cancelled':
                raise ValidationError(_('Only cancelled payments can be reset!'))
            
            today = fields.Date.today()
            if record.due_date < today:
                new_state = 'overdue'
            else:
                new_state = 'pending'
            
            record.write({'state': new_state})
            record.message_post(
                body=_('Payment reset to %s') % dict(record._fields['state'].selection).get(new_state)
            )
    
    def _create_account_move(self):
        """Create journal entry for the payment (optional integration with accounting)"""
        self.ensure_one()
        
        # Check if accounting module is installed
        if not self.env['ir.module.module'].search([('name', '=', 'account'), ('state', '=', 'installed')]):
            return
        
        # This is a basic implementation - customize based on your accounting setup
        AccountMove = self.env['account.move']
        
        # Skip if move already exists
        if self.move_id:
            return
        
        # Get default journal
        journal = self.env['account.journal'].search([('type', '=', 'sale')], limit=1)
        if not journal:
            return
        
        # Prepare move values
        move_vals = {
            'date': self.payment_date or fields.Date.today(),
            'ref': self.name,
            'journal_id': journal.id,
            'line_ids': []
        }
        
        # You would need to configure the proper accounts here
        # This is just a placeholder structure
        
        try:
            move = AccountMove.create(move_vals)
            # Uncomment when you have proper account configuration
            # move.action_post()
            self.move_id = move.id
        except Exception as e:
            # Log error but don't fail the payment marking
            self.message_post(
                body=_('Failed to create accounting entry: %s') % str(e),
                message_type='comment'
            )
    
    @api.model
    def _cron_check_overdue_payments(self):
        """Cron job to check and update overdue payments"""
        today = fields.Date.today()
        overdue_payments = self.search([
            ('state', '=', 'pending'),
            ('due_date', '<', today)
        ])
        
        if overdue_payments:
            overdue_payments.write({'state': 'overdue'})
            
            # Send notifications for newly overdue payments
            for payment in overdue_payments:
                payment.message_post(
                    body=_('Payment is now overdue by %s days. Please follow up with tenant.') % payment.days_overdue,
                    message_type='notification'
                )
    
    @api.model
    def _cron_send_payment_reminders(self):
        """Cron job to send payment reminders for upcoming due dates"""
        today = fields.Date.today()
        reminder_date = today + relativedelta(days=3)
        
        upcoming_payments = self.search([
            ('state', '=', 'pending'),
            ('due_date', '=', reminder_date)
        ])
        
        for payment in upcoming_payments:
            # Create activity for property manager
            payment.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=payment.lease_id.create_uid.id or self.env.user.id,
                summary=_('Payment Reminder'),
                note=_('Payment %s for %s is due on %s. Amount: %s %s') % 
                      (payment.name, 
                       payment.property_id.name, 
                       payment.due_date, 
                       payment.amount, 
                       payment.currency_id.symbol)
            )
    
    @api.model
    def get_payment_summary(self, date_from=None, date_to=None):
        """Get payment summary statistics
        
        Args:
            date_from: Start date for filtering (optional)
            date_to: End date for filtering (optional)
            
        Returns:
            dict: Payment statistics
        """
        domain = []
        if date_from:
            domain.append(('due_date', '>=', date_from))
        if date_to:
            domain.append(('due_date', '<=', date_to))
        
        payments = self.search(domain)
        
        return {
            'total_expected': sum(payments.mapped('amount')),
            'total_paid': sum(payments.filtered(lambda p: p.state == 'paid').mapped('amount')),
            'total_pending': sum(payments.filtered(lambda p: p.state == 'pending').mapped('amount')),
            'total_overdue': sum(payments.filtered(lambda p: p.state == 'overdue').mapped('amount')),
            'count_paid': len(payments.filtered(lambda p: p.state == 'paid')),
            'count_pending': len(payments.filtered(lambda p: p.state == 'pending')),
            'count_overdue': len(payments.filtered(lambda p: p.state == 'overdue')),
        }
    
    def name_get(self):
        """Custom name display"""
        result = []
        for record in self:
            name = f"{record.name} - {record.property_id.name} ({record.amount} {record.currency_id.symbol})"
            result.append((record.id, name))
        return result