# -*- coding: utf-8 -*-
from odoo import models, fields, api


class ProlocEquipment(models.Model):
    _name = 'proloc.equipment'
    _description = 'Équipement de Location ProLoc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string="Désignation / Modèle", required=True, tracking=True)
    serial_number = fields.Char(string="N° Série / Référence")
    category_id = fields.Many2one(
        'product.category',
        string="Catégorie d'équipement",
        required=True
    )

    # Tarification et caution
    daily_rate = fields.Float(string="Tarif Journalier (DH)", required=True, default=0.0)
    caution_required = fields.Float(string="Montant de la Caution (DH)", required=True, default=0.0)

    # Gestion des quantités du parc
    total_quantity = fields.Integer(
        string="Quantité totale en parc",
        default=1,
        tracking=True,
        help="Nombre total d'unités de cet équipement dans le parc ProLoc.",
    )
    quantity_rented = fields.Integer(
        string="En location",
        compute='_compute_quantities',
        store=True,
    )
    quantity_maintenance = fields.Integer(
        string="En maintenance",
        compute='_compute_quantities',
        store=True,
    )
    quantity_available = fields.Integer(
        string="Disponibles",
        compute='_compute_quantities',
        store=True,
    )

    # === Réapprovisionnement (pont vers module Achats standard) ===
    product_id = fields.Many2one(
        'product.product',
        string="Produit Odoo associé",
        domain="[('purchase_ok', '=', True)]",
        help="Produit lié pour générer les bons de commande de réapprovisionnement.",
    )
    supplier_id = fields.Many2one(
        'res.partner',
        string="Fournisseur habituel",
        domain="[('supplier_rank', '>', 0)]",
    )
    reorder_qty = fields.Integer(
        string="Qté à réapprovisionner",
        default=1,
        help="Nombre d'unités à commander par défaut.",
    )

    # Relations inverses utilisées pour les calculs de quantité
    rental_line_ids = fields.One2many(
        'proloc.rental.line', 'equipment_id', string='Lignes de location')
    maintenance_ticket_ids = fields.One2many(
        'proloc.maintenance.ticket', 'equipment_id', string='Tickets maintenance')

    # Statut global déduit automatiquement des quantités
    status = fields.Selection([
        ('available', 'Disponible'),
        ('rented', 'En location'),
        ('maintenance', 'En maintenance'),
        ('scrapped', 'Mis au rebut'),
    ], string="Statut", compute='_compute_status', store=True, tracking=True)

    @api.depends(
        'total_quantity',
        'rental_line_ids.quantity',
        'rental_line_ids.order_id.state',
        'maintenance_ticket_ids.quantity',
        'maintenance_ticket_ids.state',
    )
    def _compute_quantities(self):
        for eq in self:
            rented = sum(
                l.quantity for l in eq.rental_line_ids
                if l.order_id.state == 'active'
            )
            in_maint = sum(
                t.quantity for t in eq.maintenance_ticket_ids
                if t.state not in ('done', 'scrapped')
            )
            eq.quantity_rented = rented
            eq.quantity_maintenance = in_maint
            eq.quantity_available = max(0, eq.total_quantity - rented - in_maint)

    @api.depends('quantity_available', 'quantity_maintenance', 'quantity_rented', 'total_quantity')
    def _compute_status(self):
        for eq in self:
            if eq.total_quantity <= 0:
                eq.status = 'scrapped'
            elif eq.quantity_available > 0:
                eq.status = 'available'
            elif eq.quantity_maintenance > 0:
                eq.status = 'maintenance'
            else:
                eq.status = 'rented'

    def action_create_purchase_order(self):
        """Crée un bon de commande dans le module Achats standard."""
        self.ensure_one()
        po_vals = {
            'partner_id': self.supplier_id.id if self.supplier_id else False,
        }

        if self.product_id:
            # Ligne d'achat complète si un produit Odoo est associé
            po_vals['order_line'] = [(0, 0, {
                'product_id': self.product_id.id,
                'name': f"Réapprovisionnement — {self.name}",
                'product_qty': self.reorder_qty or 1,
                'price_unit': self.product_id.standard_price or 0.0,
                'date_planned': fields.Datetime.now(),
            })]
        else:
            # Ligne de note si aucun produit lié — l'utilisateur complète manuellement
            po_vals['order_line'] = [(0, 0, {
                'display_type': 'line_note',
                'name': (
                    f"Réapprovisionnement : {self.name}\n"
                    f"Quantité souhaitée : {self.reorder_qty or 1}\n"
                    f"(Veuillez lier un produit Odoo à cet équipement pour "
                    f"pré-remplir automatiquement)"
                ),
            })]

        po = self.env['purchase.order'].create(po_vals)
        return {
            'type': 'ir.actions.act_window',
            'name': "Bon de Commande — Réapprovisionnement",
            'res_model': 'purchase.order',
            'res_id': po.id,
            'view_mode': 'form',
            'target': 'current',
        }
