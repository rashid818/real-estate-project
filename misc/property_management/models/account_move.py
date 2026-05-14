from odoo import models, fields, api, _


class AccountMove(models.Model):
    _inherit = 'account.move'
    
    lease_id = fields.Many2one(
        'property.lease',
        string='Lease Agreement',
        help='Link to property lease agreement',
        copy=False,
        tracking=True
    )
    
    property_id = fields.Many2one(
        'property.property',
        string='Property',
        related='lease_id.property_id',
        store=True,
        readonly=True
    )
    
    tenant_id = fields.Many2one(
        'property.tenant',
        string='Tenant',
        related='lease_id.tenant_id',
        store=True,
        readonly=True
    )
    
    # Optional: Add payment schedule reference
    # payment_schedule_id = fields.Many2one(
    #     'lease.payment.schedule',
    #     string='Payment Schedule Item',
    #     help='Link to specific payment in schedule',
    #     copy=False
    # )


    