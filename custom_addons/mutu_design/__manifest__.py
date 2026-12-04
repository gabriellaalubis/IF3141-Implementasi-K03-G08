{
    'name': 'MUTU – Ruang Desain',
    'summary': 'Digital Design Workflow and Revision Management System',
    'version': '17.0.1.0.0',
    'author': 'IF3141 K03 G08',
    'license': 'LGPL-3',
    'category': 'Productivity',
    'depends': ['base', 'web', 'portal', 'mail', 'auth_signup'],
    'data': ['security/groups.xml', 'security/ir.model.access.csv', 'views/menu.xml', 'views/backend.xml'],
    'external_dependencies': {'python': ['xlsxwriter']},
    'application': True,
    'installable': True,
}
