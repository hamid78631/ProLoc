# -*- coding: utf-8 -*-
{
    'name': "ProLoc — Gestion de location d'outillage",
    'version': '17.0.1.0.0',
    'category': 'Inventory/Rental',
    'summary': "Gestion du cycle complet de location d'outillage pour ProLoc Outillage",
    'description': """
ProLoc — Gestion de location d'outillage
=========================================
Module spécifique pour la gestion du cycle complet de location 
d'outillage pour l'entreprise ProLoc Outillage SARL.

Fonctionnalités principales
---------------------------
* Contrats de location avec workflow d'états
  (draft -> confirmed -> in_progress -> returned -> invoiced)
* Lignes de contrat (outils loués, période, tarif)
* Gestion des cautions (versement, restitution, retenue)
* Inspection au retour (état, dommages éventuels)
* Catégorisation des outils
* Extension de la fiche produit Odoo pour les tarifs de location
* Intégration avec Inventaire, Facturation, Achats et Maintenance

Développé dans le cadre du cours de Conception de SI.
""",
    'author': "Étudiant — Cours Conception SI",
    'website': 'https://www.proloc.ma',
    'license': 'LGPL-3',

    # === Dépendances ===
    # Le module ne peut s'installer que si ces modules Odoo sont déjà installés.
    'depends': [
        'base',           # toujours requis
        'contacts',       # gestion des clients (B2B/B2C)
        'stock',          # inventaire (outils-produits, suivi par n° de série)
        'account',        # facturation
        'purchase',       # achats (réapprovisionnement du parc, prestataires)
        'maintenance',    # interventions préventives/curatives
    ],

    # === Fichiers à charger ===
    # On ajoutera ces lignes au fur et à mesure du développement.
    'data': [
        # --- Sécurité ---
        # 'security/security_groups.xml',
        # 'security/ir.model.access.csv',

        # --- Données initiales ---
        # 'data/rental_sequence.xml',

        # --- Vues ---
        # 'views/tool_category_views.xml',
        # 'views/product_template_views.xml',
        # 'views/rental_order_views.xml',
        # 'views/rental_inspection_views.xml',
        # 'views/menus.xml',

        # --- Rapports ---
        # 'reports/rental_order_report.xml',
        # 'reports/rental_order_template.xml',
    ],

    # === Métadonnées ===
    'installable': True,       # module installable depuis Apps
    'application': True,       # apparait comme une "Application" (icône dans le menu principal)
    'auto_install': False,     # ne s'installe pas automatiquement
}
