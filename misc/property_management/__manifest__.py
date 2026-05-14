{
    'name': 'Real Estate Property Management',
    'version': '18.0.1.0.0',
    'category': 'Real Estate',
    'summary': 'Manage Properties, Tenants, Leases, and Maintenance',
    'description': """
        Property Management System
        ==========================
        * Manage multiple properties
        * Track tenants and lease agreements
        * Monitor rent payments
        * Handle maintenance requests
        * Generate property reports
    """,
    'author': 'MRAN',
    # 'website': 'https://github.com/yourusername/property_management',
    'depends': ['base', 'mail', 'account'],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'data/property_data.xml',
        'views/property_views.xml',
        'views/tenant_views.xml',
        'views/lease_views.xml',
        'views/maintenance_views.xml',
        # 'views/payment_views.xml',
        'views/account_move_views.xml',
        'views/menu_views.xml',
        'report/property_report_templates.xml',
    ],

    "assets": {
        "web.assets_backend": [
            # "property_management/static/src/js/property_image_viewer.js",
            # "property_management/static/src/js/property_image_viewer_dialog.js",
            # "property_management/static/src/xml/property_image_viewer.xml",
            # "property_management/static/src/css/property_image_viewer.css",
        ],
    },

    'demo': [],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
}
