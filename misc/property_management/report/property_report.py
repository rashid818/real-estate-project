# File: report/property_report.py
from odoo import models, api, fields, _


class PropertyReport(models.AbstractModel):
    _name = 'report.property_management.property_report_template'
    _description = 'Property Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        """Generate report data for properties"""
        properties = self.env['property.property'].browse(docids)
        
        report_data = []
        for prop in properties:
            # Get active lease
            active_lease = prop.lease_ids.filtered(lambda l: l.state == 'active')
            
            # Calculate statistics
            total_leases = len(prop.lease_ids)
            total_maintenance = len(prop.maintenance_ids)
            total_maintenance_cost = sum(prop.maintenance_ids.mapped('cost'))
            
            # Payment statistics
            if active_lease:
                payments = active_lease.payment_ids
                total_paid = sum(payments.filtered(lambda p: p.state == 'paid').mapped('amount'))
                total_pending = sum(payments.filtered(lambda p: p.state == 'pending').mapped('amount'))
                total_overdue = sum(payments.filtered(lambda p: p.state == 'overdue').mapped('amount'))
            else:
                total_paid = total_pending = total_overdue = 0
            
            report_data.append({
                'property': prop,
                'active_lease': active_lease[0] if active_lease else None,
                'total_leases': total_leases,
                'total_maintenance': total_maintenance,
                'total_maintenance_cost': total_maintenance_cost,
                'total_paid': total_paid,
                'total_pending': total_pending,
                'total_overdue': total_overdue,
            })
        
        return {
            'doc_ids': docids,
            'doc_model': 'property.property',
            'docs': properties,
            'report_data': report_data,
            'print_date': fields.Datetime.now(),
        }
        


class LeaseReport(models.AbstractModel):
    _name = 'report.property_management.lease_report_template'
    _description = 'Lease Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        """Generate report data for leases"""
        leases = self.env['property.lease'].browse(docids)
        
        return {
            'doc_ids': docids,
            'doc_model': 'property.lease',
            'docs': leases,
            'print_date': fields.Datetime.now(),
        }


class PaymentReport(models.AbstractModel):
    _name = 'report.property_management.payment_report_template'
    _description = 'Payment Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        """Generate payment report"""
        payments = self.env['property.payment'].browse(docids)
        
        # Calculate totals
        total_amount = sum(payments.mapped('amount'))
        paid_amount = sum(payments.filtered(lambda p: p.state == 'paid').mapped('amount'))
        pending_amount = sum(payments.filtered(lambda p: p.state == 'pending').mapped('amount'))
        overdue_amount = sum(payments.filtered(lambda p: p.state == 'overdue').mapped('amount'))
        
        return {
            'doc_ids': docids,
            'doc_model': 'property.payment',
            'docs': payments,
            'total_amount': total_amount,
            'paid_amount': paid_amount,
            'pending_amount': pending_amount,
            'overdue_amount': overdue_amount,
            'print_date': fields.Datetime.now(),
        }
