{
    'name': 'Property Website Theme',
    'description': 'Custom Light Theme for Property Listing Platform',
    'version': '18.0.1.0.0',
    'category': 'Theme/eCommerce',
    'author': 'YourName',        
    'depends': ['website'],
    'data': [
        # 'views/assets.xml',
        # 'views/header_footer.xml',
        'views/homepage.xml',
        'views/aboutus.xml',
        'views/properties.xml'
    ],
    'assets': {
        'web.assets_frontend': [
            'odoo_property_theme/static/src/scss/style.scss',
            # 'odoo_property_theme/static/src/css/homepage_style.css',
        ],
    },
    'installable': True,
    'application': False,
}
