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
            
            # Invoice / payment statistics
            if active_lease:
                today = fields.Date.today()
                lease = active_lease[0]
                posted_invoices = lease.invoice_ids.filtered(
                    lambda inv: inv.move_type == 'out_invoice' and inv.state == 'posted'
                )
                unpaid_invoices = posted_invoices.filtered(
                    lambda inv: inv.payment_state in ('not_paid', 'partial') and inv.amount_residual > 0
                )
                overdue_invoices = unpaid_invoices.filtered(
                    lambda inv: inv.invoice_date_due and inv.invoice_date_due < today
                )
                pending_invoices = unpaid_invoices.filtered(lambda inv: inv not in overdue_invoices)
                total_overdue = sum(overdue_invoices.mapped('amount_residual'))
                total_pending = sum(pending_invoices.mapped('amount_residual'))
                total_paid = sum(posted_invoices.mapped('amount_total')) - total_overdue - total_pending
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
