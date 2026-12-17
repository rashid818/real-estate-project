# File: models/property_lease.py
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from dateutil.relativedelta import relativedelta

class PropertyLease(models.Model):
    _name = 'property.lease'
    _description = 'Property Lease Agreement'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'start_date desc'
    
    name = fields.Char(string='Lease Reference', required=True, copy=False, readonly=True, default='New')
    property_id = fields.Many2one('property.property', string='Property', required=True, tracking=True)
    tenant_id = fields.Many2one('property.tenant', string='Tenant', required=True, tracking=True)
    
    start_date = fields.Date(string='Start Date', required=True, tracking=True)
    end_date = fields.Date(string='End Date', required=True, tracking=True)
    duration_months = fields.Integer(string='Duration (Months)', compute='_compute_duration', store=True)
    
    monthly_rent = fields.Monetary(string='Monthly Rent', required=True, currency_field='currency_id', tracking=True)
    security_deposit = fields.Monetary(string='Security Deposit', currency_field='currency_id', tracking=True)
    currency_id = fields.Many2one('res.currency', string='Currency', 
                                   default=lambda self: self.env.company.currency_id)
    
    # Billing Configuration
    billing_cycle = fields.Selection([
        ('monthly', 'Monthly'),
        ('quarterly', 'Quarterly'),
        ('half_yearly', 'Half Yearly'),
        ('yearly', 'Yearly')
    ], string='Billing Cycle', default='monthly', required=True, tracking=True)
    
    payment_day = fields.Integer(string='Payment Day of Month', default=1, 
                                  help='Day of the month when rent is due')
    payment_method = fields.Selection([
        ('bank_transfer', 'Bank Transfer'),
        ('cash', 'Cash'),
        ('check', 'Check'),
        ('online', 'Online Payment')
    ], string='Payment Method', default='bank_transfer')
    
    # Invoice Auto-generation
    next_invoice_date = fields.Date(string='Next Invoice Date', compute='_compute_next_invoice_date', store=True)
    auto_generate_invoice = fields.Boolean(string='Auto Generate Invoice', default=True,
                                           help='Automatically generate recurring invoices')
    invoice_advance_days = fields.Integer(string='Invoice Advance Days', default=5,
                                          help='Generate invoice X days before due date')
    
    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active'),
        ('expired', 'Expired'),
        ('terminated', 'Terminated')
    ], string='Status', default='draft', required=True, tracking=True)
    
    notes = fields.Text(string='Terms & Conditions')
    
    # Relations
    invoice_ids = fields.One2many('account.move', 'lease_id', string='Invoices')
    
    # Computed fields
    invoice_count = fields.Integer(string='Invoice Count', compute='_compute_invoice_count')
    total_invoiced = fields.Monetary(string='Total Invoiced', compute='_compute_invoice_stats', 
                                     currency_field='currency_id', store=True)
    total_paid = fields.Monetary(string='Total Paid', compute='_compute_invoice_stats', 
                                currency_field='currency_id', store=True)
    total_due = fields.Monetary(string='Total Due', compute='_compute_invoice_stats', 
                               currency_field='currency_id', store=True)
    payment_status = fields.Selection([
        ('up_to_date', 'Up to Date'),
        ('pending', 'Pending'),
        ('overdue', 'Overdue')
    ], string='Payment Status', compute='_compute_invoice_stats', store=True)
    
    # Products for invoicing
    rent_product_id = fields.Many2one('product.product', string='Rent Product',
                                      help='Product to use for rent invoice lines',
                                      domain=[('type', '=', 'service')])
    deposit_product_id = fields.Many2one('product.product', string='Deposit Product',
                                         help='Product to use for security deposit invoice lines',
                                         domain=[('type', '=', 'service')])
    
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('property.lease') or 'New'
        return super().create(vals_list)

    @api.depends('start_date', 'end_date')
    def _compute_duration(self):
        for record in self:
            if record.start_date and record.end_date and record.end_date >= record.start_date:
                delta = relativedelta(record.end_date + relativedelta(days=1), record.start_date)
                record.duration_months = max(0, delta.years * 12 + delta.months)
            else:
                record.duration_months = 0

    @api.depends('invoice_ids')
    def _compute_invoice_count(self):
        for record in self:
            record.invoice_count = len(record.invoice_ids)

    @api.depends('invoice_ids', 'invoice_ids.move_type', 'invoice_ids.state',
                 'invoice_ids.payment_state', 'invoice_ids.amount_total',
                 'invoice_ids.amount_residual', 'invoice_ids.invoice_date_due')
    def _compute_invoice_stats(self):
        today = fields.Date.today()
        for record in self:
            posted_invoices = record.invoice_ids.filtered(
                lambda inv: inv.move_type == 'out_invoice' and inv.state == 'posted'
            )
            total_invoiced = sum(posted_invoices.mapped('amount_total'))
            total_due = 0.0
            for inv in posted_invoices:
                if inv.payment_state in ('paid', 'in_payment', 'reversed'):
                    continue
                total_due += inv.amount_residual

            record.total_invoiced = total_invoiced
            record.total_due = total_due
            record.total_paid = total_invoiced - total_due

            unpaid_invoices = posted_invoices.filtered(
                lambda inv: inv.payment_state in ('not_paid', 'partial') and inv.amount_residual > 0
            )
            overdue_invoices = unpaid_invoices.filtered(
                lambda inv: inv.invoice_date_due and inv.invoice_date_due < today
            )

            if overdue_invoices:
                record.payment_status = 'overdue'
            elif unpaid_invoices:
                record.payment_status = 'pending'
            else:
                record.payment_status = 'up_to_date'

    @api.depends('invoice_ids', 'invoice_ids.state', 'invoice_ids.invoice_date',
                 'invoice_ids.move_type', 'billing_cycle', 'start_date', 'end_date', 'state')
    def _compute_next_invoice_date(self):
        for record in self:
            if record.state != 'active' or not record.start_date:
                record.next_invoice_date = False
                continue

            # Consider non-cancelled customer invoices so draft invoices advance the cycle
            # and prevent duplicate draft invoice creation on consecutive cron runs.
            last_invoice = record.invoice_ids.filtered(
                lambda inv: inv.move_type == 'out_invoice'
                and inv.state != 'cancel'
                and inv.invoice_date
            ).sorted('invoice_date', reverse=True)[:1]

            if last_invoice:
                base_date = last_invoice.invoice_date
            else:
                base_date = record.start_date

            # Calculate next date based on billing cycle
            if record.billing_cycle == 'monthly':
                next_date = base_date + relativedelta(months=1)
            elif record.billing_cycle == 'quarterly':
                next_date = base_date + relativedelta(months=3)
            elif record.billing_cycle == 'half_yearly':
                next_date = base_date + relativedelta(months=6)
            elif record.billing_cycle == 'yearly':
                next_date = base_date + relativedelta(years=1)
            else:
                next_date = False

            # Ensure next date doesn't exceed lease end date
            if next_date and record.end_date and next_date > record.end_date:
                record.next_invoice_date = False
            else:
                record.next_invoice_date = next_date
    
    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for record in self:
            if record.start_date and record.end_date and record.start_date >= record.end_date:
                raise ValidationError(_('End date must be after start date!'))
    
    @api.constrains('payment_day')
    def _check_payment_day(self):
        for record in self:
            if record.payment_day < 1 or record.payment_day > 31:
                raise ValidationError(_('Payment day must be between 1 and 31!'))
    
    def action_activate(self):
        """Activate lease and generate initial invoice"""
        today = fields.Date.today()
        for record in self:
            if record.state != 'draft':
                raise ValidationError(_('Only draft leases can be activated!'))
            if record.property_id.state in ('sold', 'maintenance'):
                raise ValidationError(_(
                    'Cannot activate lease because property %s is currently %s!'
                ) % (record.property_id.name, dict(record.property_id._fields['state'].selection).get(record.property_id.state)))
            if record.end_date and record.end_date < today:
                raise ValidationError(_('Cannot activate a lease whose end date is in the past!'))

            # Check for overlapping active leases on the same property
            overlapping = self.search([
                ('property_id', '=', record.property_id.id),
                ('state', '=', 'active'),
                ('id', '!=', record.id)
            ])
            if overlapping:
                raise ValidationError(_('There is already an active lease for this property!'))

            record.state = 'active'
            record.property_id.state = 'rented'

            existing_invoices = record.invoice_ids.filtered(
                lambda inv: inv.move_type == 'out_invoice' and inv.state != 'cancel'
            )
            if not existing_invoices:
                record._generate_initial_invoice()
                record._message_log(
                    body=_('Lease activated. Initial invoice generated with rent and security deposit.')
                )
            else:
                record._message_log(body=_('Lease activated.'))

    def action_terminate(self):
        for record in self:
            if record.state != 'active':
                raise ValidationError(_('Only active leases can be terminated!'))
            record.write({'state': 'terminated'})
            if record.property_id.state == 'rented':
                record.property_id.state = 'available'
            record._message_log(body=_('Lease has been terminated.'))

    def action_expire(self):
        for record in self:
            if record.state != 'active':
                raise ValidationError(_('Only active leases can be marked as expired!'))
            record.write({'state': 'expired'})
            if record.property_id.state == 'rented':
                record.property_id.state = 'available'
            record._message_log(body=_('Lease has expired.'))
    
    def _get_invoice_due_date(self, invoice_date):
        """Calculate invoice due date based on payment day"""
        try:
            due_date = invoice_date.replace(day=min(self.payment_day, 28))
        except ValueError:
            due_date = invoice_date.replace(day=28)
        
        # If due date is before invoice date, move to next month
        if due_date < invoice_date:
            due_date = due_date + relativedelta(months=1)
        
        return due_date
    
    def _get_rent_amount_for_cycle(self):
        """Calculate rent amount based on billing cycle"""
        self.ensure_one()
        if self.billing_cycle == 'monthly':
            return self.monthly_rent
        elif self.billing_cycle == 'quarterly':
            return self.monthly_rent * 3
        elif self.billing_cycle == 'half_yearly':
            return self.monthly_rent * 6
        elif self.billing_cycle == 'yearly':
            return self.monthly_rent * 12
        return self.monthly_rent
    
    def _generate_initial_invoice(self):
        """Generate first invoice with rent and security deposit"""
        self.ensure_one()
        
        if not self.tenant_id.partner_id:
            raise ValidationError(_('Tenant must have a linked partner to generate invoices!'))
        
        # Get or create default products
        rent_product = self.rent_product_id or self._get_default_rent_product()
        deposit_product = self.deposit_product_id or self._get_default_deposit_product()
        
        invoice_date = self.start_date
        due_date = self._get_invoice_due_date(invoice_date)
        
        invoice_lines = []
        
        # Add rent line
        rent_amount = self._get_rent_amount_for_cycle()
        invoice_lines.append((0, 0, {
            'product_id': rent_product.id,
            'name': _('Rent - %s (%s)') % (self.property_id.name, self.billing_cycle.replace('_', ' ').title()),
            'quantity': 1,
            'price_unit': rent_amount,
            'tax_ids': [(6, 0, rent_product.taxes_id.ids)],
        }))
        
        # Add security deposit line if applicable
        if self.security_deposit > 0:
            invoice_lines.append((0, 0, {
                'product_id': deposit_product.id,
                'name': _('Security Deposit - %s') % self.property_id.name,
                'quantity': 1,
                'price_unit': self.security_deposit,
                'tax_ids': [(6, 0, deposit_product.taxes_id.ids)],
            }))
        
        # Create invoice
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.tenant_id.partner_id.id,
            'lease_id': self.id,
            'invoice_date': invoice_date,
            'invoice_date_due': due_date,
            'invoice_line_ids': invoice_lines,
            'narration': _('Initial invoice for lease %s') % self.name,
        })
        
        return invoice
    
    def _generate_recurring_invoice(self):
        """Generate recurring rent invoice (called by cron)"""
        self.ensure_one()
        
        if not self.tenant_id.partner_id:
            raise ValidationError(_('Tenant must have a linked partner to generate invoices!'))
        
        rent_product = self.rent_product_id or self._get_default_rent_product()
        
        invoice_date = self.next_invoice_date or fields.Date.today()
        due_date = self._get_invoice_due_date(invoice_date)
        
        rent_amount = self._get_rent_amount_for_cycle()
        
        invoice_lines = [(0, 0, {
            'product_id': rent_product.id,
            'name': _('Rent - %s (%s)') % (self.property_id.name, self.billing_cycle.replace('_', ' ').title()),
            'quantity': 1,
            'price_unit': rent_amount,
            'tax_ids': [(6, 0, rent_product.taxes_id.ids)],
        })]
        
        # Create invoice
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.tenant_id.partner_id.id,
            'lease_id': self.id,
            'invoice_date': invoice_date,
            'invoice_date_due': due_date,
            'invoice_line_ids': invoice_lines,
            'narration': _('Recurring invoice for lease %s') % self.name,
        })
        
        return invoice
    
    def _get_default_rent_product(self):
        """Get or create default rent product"""
        product = self.env['product.product'].search([
            ('default_code', '=', 'PROP_RENT')
        ], limit=1)
        
        if not product:
            product = self.env['product.product'].create({
                'name': 'Property Rent',
                'default_code': 'PROP_RENT',
                'type': 'service',
                'list_price': 0.0,
                'purchase_ok': False,
                'sale_ok': True,
            })
        
        return product
    
    def _get_default_deposit_product(self):
        """Get or create default security deposit product"""
        product = self.env['product.product'].search([
            ('default_code', '=', 'PROP_DEPOSIT')
        ], limit=1)
        
        if not product:
            product = self.env['product.product'].create({
                'name': 'Security Deposit',
                'default_code': 'PROP_DEPOSIT',
                'type': 'service',
                'list_price': 0.0,
                'purchase_ok': False,
                'sale_ok': True,
            })
        
        return product
    
    def action_view_invoices(self):
        """Open invoice list view"""
        return {
            'name': _('Lease Invoices'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('lease_id', '=', self.id)],
            'context': {
                'default_move_type': 'out_invoice',
                'default_partner_id': self.tenant_id.partner_id.id,
                'default_lease_id': self.id,
                'create': False,  # Prevent manual invoice creation from this view
            }
        }
    
    def action_create_invoice(self):
        """Manually create a recurring invoice"""
        self.ensure_one()
        if self.state != 'active':
            raise ValidationError(_('Can only create invoices for active leases!'))
        
        invoice = self._generate_recurring_invoice()
        
        return {
            'name': _('Invoice'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': invoice.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
        }
    
    @api.model
    def _cron_generate_recurring_invoices(self):
        """Cron job to auto-generate recurring invoices"""
        today = fields.Date.today()

        leases = self.search([
            ('state', '=', 'active'),
            ('auto_generate_invoice', '=', True),
            ('next_invoice_date', '!=', False),
        ])

        for lease in leases:
            advance_days = max(0, lease.invoice_advance_days or 0)
            if lease.next_invoice_date > today + relativedelta(days=advance_days):
                continue
            try:
                lease._generate_recurring_invoice()
                lease._message_log(
                    body=_('Recurring invoice generated automatically on %s') % today
                )
            except Exception as e:
                lease._message_log(
                    body=_('Failed to generate recurring invoice: %s') % str(e),
                )

    @api.model
    def _cron_check_expiring_leases(self):
        """Cron job to check leases expiring in the next 30 days"""
        today = fields.Date.today()
        expiring_date = today + relativedelta(days=30)

        expiring_leases = self.search([
            ('state', '=', 'active'),
            ('end_date', '<=', expiring_date),
            ('end_date', '>=', today)
        ])
        todo_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        summary_text = _('Lease Expiring Soon')

        for lease in expiring_leases:
            existing_activity = lease.activity_ids.filtered(
                lambda act: (not todo_type or act.activity_type_id == todo_type)
                and act.summary == summary_text
            )
            if existing_activity:
                continue
            lease.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=lease.create_uid.id or self.env.user.id,
                summary=summary_text,
                note=_('Lease %s for property %s is expiring on %s') % (
                    lease.name, lease.property_id.name, lease.end_date
                )
            )

    @api.model
    def _cron_expire_leases(self):
        """Cron job to automatically expire leases past their end date"""
        today = fields.Date.today()
        ended_leases = self.search([
            ('state', '=', 'active'),
            ('end_date', '<', today),
        ])
        if ended_leases:
            ended_leases.action_expire()

    @api.model
    def _cron_update_payment_status(self):
        """Cron job to refresh stored payment_status as due dates pass"""
        leases = self.search([('state', '=', 'active')])
        if leases:
            leases._compute_invoice_stats()