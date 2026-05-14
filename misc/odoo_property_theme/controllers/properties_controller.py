from odoo import http
from odoo.http import request


class PropertyController(http.Controller):

    @http.route('/properties', type='http', auth='public', website=True)
    def properties_list(self, **kwargs):
        """Display all properties"""
        properties = request.env['property.property'].search([])
        Attachment = request.env['ir.attachment'].sudo()

        attachments = Attachment.search([
            ('res_model', '=', 'property.property'),
            ('res_id', 'in', properties.ids),
            ('mimetype', 'in', ['image/jpeg', 'image/png', 'image/webp']),
        ], order='create_date asc')

        # one image per property (first one)
        image_map = {}
        for att in attachments:
            if att.res_id not in image_map:
                image_map[att.res_id] = att
        
        return request.render('odoo_property_theme.properties_list_page', {
            'properties': properties,
            'image_map': image_map,
        })

    @http.route('/property/<int:property_id>', type='http', auth='public', website=True)
    def property_detail(self, property_id, **kwargs):
        """Display single property details"""
        property = request.env['property.property'].browse(property_id)
        
        # Check if property exists
        if not property.exists():
            return request.redirect('/properties')

        attachments = request.env['ir.attachment'].sudo().search([
            ('res_model', '=', 'property.property'),
            ('res_id', '=', property.id),
            ('mimetype', 'in', ['image/jpeg', 'image/png', 'image/webp']),
        ], order='create_date asc')
        
        return request.render('odoo_property_theme.property_detail_page', {
            'property': property,
            'images': attachments,
        })