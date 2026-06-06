# -*- coding: utf-8 -*-
from datetime import timedelta
from odoo import models, fields, api
from odoo.exceptions import ValidationError, UserError


class ProlocRentalRequest(models.Model):
    """Demande de location initiale du client (étape amont du contrat).

    Aligné sur le BPMN P1 : le conseiller reçoit la demande, vérifie la
    disponibilité, puis convertit en contrat (rental.order) ou refuse.
    """
    _name = 'proloc.rental.request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = "Demande Initiale de Location"
    _order = 'date_request desc, id desc'

    name = fields.Char(
        string='Référence Demande',
        required=True, copy=False, readonly=True,
        default='Nouveau'
    )
    client_id = fields.Many2one('res.partner', string='Client', required=True, tracking=True)
    date_request = fields.Date(string='Date de Demande', default=fields.Date.context_today)
    state = fields.Selection([
        ('draft', 'Demande Reçue'),
        ('converted', 'Converti en Contrat'),
    ], string='État', default='draft', tracking=True)

    # Détail de la demande : quel outil, combien, pour combien de temps
    equipment_id = fields.Many2one(
        'proloc.equipment', string='Outil demandé',
        domain="[('status', '=', 'available')]",
    )
    quantity = fields.Integer(string='Quantité demandée', default=1)
    duration_days = fields.Integer(string='Durée souhaitée (jours)', default=1)

    # Prix journalier (pré-rempli depuis l'outil, modifiable, remise B2B auto)
    price_unit = fields.Float(string='Prix journalier (DH)')
    price_subtotal = fields.Float(
        string='Sous-total estimé (DH)',
        compute='_compute_subtotal',
        store=True,
    )

    # Lien vers le contrat créé
    order_id = fields.Many2one(
        'proloc.rental.order', string='Contrat généré', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'Nouveau') == 'Nouveau':
                seq = self.env['ir.sequence'].next_by_code('proloc.rental.request') or '0001'
                vals['name'] = f"DEM/{fields.Date.today().strftime('%Y/%m')}/{seq}"
        return super().create(vals_list)

    @api.onchange('equipment_id', 'client_id')
    def _onchange_equipment_client(self):
        """Pré-remplit le prix avec remise B2B automatique de 10 %."""
        if self.equipment_id:
            rate = self.equipment_id.daily_rate
            if self.client_id and self.client_id.is_company:
                self.price_unit = rate * 0.90
            else:
                self.price_unit = rate

    @api.depends('quantity', 'duration_days', 'price_unit')
    def _compute_subtotal(self):
        for rec in self:
            rec.price_subtotal = rec.quantity * rec.duration_days * rec.price_unit

    def action_view_order(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Contrat de Location',
            'res_model': 'proloc.rental.order',
            'res_id': self.order_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_convert_to_order(self):
        """Convertit la demande validée en un contrat de location officiel.

        Crée automatiquement :
        - Un contrat (proloc.rental.order) avec la ligne d'équipement
        - Une facture brouillon dans le module standard Facturation
        """
        self.ensure_one()
        self.write({'state': 'converted'})

        # Calculer la date de fin prévue
        date_start = fields.Date.today()
        date_end = date_start + timedelta(days=max(1, self.duration_days))

        order = self.env['proloc.rental.order'].create({
            'client_id': self.client_id.id,
            'request_id': self.id,
            'date_start': date_start,
            'date_end': date_end,
        })

        # Créer la ligne depuis la demande si un outil est précisé
        if self.equipment_id:
            self.env['proloc.rental.line'].create({
                'order_id': order.id,
                'equipment_id': self.equipment_id.id,
                'quantity': self.quantity or 1,
                'duration_days': self.duration_days or 1,
                'price_unit': self.price_unit,
            })

        self.order_id = order

        return {
            'name': 'Contrat généré',
            'type': 'ir.actions.act_window',
            'res_model': 'proloc.rental.order',
            'res_id': order.id,
            'view_mode': 'form',
            'target': 'current',
        }


class ProlocRentalOrder(models.Model):
    """Contrat de location.

    Workflow BPMN P1 :
    draft -> sent -> confirmed (caution OK + facture créée) -> active (outil remis)
    -> returned (outil rendu + facture validée) -> done.
    """
    _name = 'proloc.rental.order'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = "Contrat de Location"
    _order = 'date_start desc, id desc'

    name = fields.Char(
        string='Numéro de Contrat',
        required=True, copy=False, readonly=True,
        default='Nouveau'
    )
    client_id = fields.Many2one('res.partner', string='Client', required=True, tracking=True)
    request_id = fields.Many2one('proloc.rental.request', string="Demande d'origine", readonly=True)
    date_start = fields.Date(string='Date Début', required=True, default=fields.Date.context_today)
    date_end = fields.Date(string='Date Fin', required=True)
    rental_line_ids = fields.One2many('proloc.rental.line', 'order_id', string='Lignes de matériel')
    total_caution = fields.Float(string='Total Caution (DH)', compute='_compute_totals', store=True)
    total_rental_cost = fields.Float(string='Total Location (DH)', compute='_compute_totals', store=True)
    state = fields.Selection([
        ('draft', 'Brouillon'),
        ('sent', 'Devis Envoyé'),
        ('confirmed', 'Caution Validée'),
        ('active', 'En Cours (Outil Récupéré)'),
        ('returned', 'Matériel Retourné'),
        ('done', 'Terminé'),
    ], string='État', default='draft', tracking=True)

    # Lien vers la facture standard Odoo Facturation
    invoice_id = fields.Many2one(
        'account.move',
        string='Facture de Location',
        readonly=True,
        copy=False,
        ondelete='set null',
    )
    invoice_count = fields.Integer(string='Nb Factures', compute='_compute_invoice_count')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'Nouveau') == 'Nouveau':
                seq = self.env['ir.sequence'].next_by_code('proloc.rental.order') or '0001'
                vals['name'] = f"CONTRAT/{fields.Date.today().strftime('%Y')}/{seq}"
        return super().create(vals_list)

    @api.constrains('date_start', 'date_end')
    def _check_rental_dates(self):
        for order in self:
            if order.date_start and order.date_end and order.date_end < order.date_start:
                raise ValidationError(
                    "La date de fin de location ne peut pas être antérieure à la date de début !"
                )

    @api.depends(
        'rental_line_ids',
        'rental_line_ids.price_subtotal',
        'rental_line_ids.quantity',
        'rental_line_ids.equipment_id',
        'rental_line_ids.equipment_id.caution_required',
    )
    def _compute_totals(self):
        for order in self:
            order.total_rental_cost = sum(line.price_subtotal for line in order.rental_line_ids)
            order.total_caution = sum(
                line.equipment_id.caution_required * line.quantity
                for line in order.rental_line_ids
                if line.equipment_id
            )

    @api.depends('invoice_id')
    def _compute_invoice_count(self):
        for order in self:
            order.invoice_count = 1 if order.invoice_id else 0

    # === Boutons de workflow ===

    def action_send_quotation(self):
        """Vérifie la disponibilité avant d'envoyer le devis."""
        self.ensure_one()
        for line in self.rental_line_ids:
            if line.equipment_id.quantity_available < line.quantity:
                raise ValidationError(
                    f"Stock insuffisant pour '{line.equipment_id.name}' : "
                    f"{line.equipment_id.quantity_available} disponible(s), "
                    f"{line.quantity} demandé(s). Impossible d'envoyer le devis."
                )
        self.write({'state': 'sent'})

    def action_confirm_deposit(self):
        """Valide la caution et crée la facture dans le module Facturation standard."""
        self.ensure_one()
        invoice = self._create_rental_invoice()
        self.write({'state': 'confirmed', 'invoice_id': invoice.id})

    def action_pickup_equipment(self):
        """Remet l'outil au client (disponibilité déjà vérifiée à l'envoi du devis)."""
        self.ensure_one()
        self.write({'state': 'active'})

    def action_return_equipment(self):
        """Ouvre l'assistant d'inspection à la restitution."""
        self.ensure_one()
        # Pré-créer le wizard avec les lignes depuis le contrat
        wizard = self.env['proloc.return.wizard'].create({
            'order_id': self.id,
            'line_ids': [(0, 0, {
                'equipment_id': line.equipment_id.id,
                'quantity_rented': line.quantity,
            }) for line in self.rental_line_ids],
        })
        return {
            'name': "Inspection à la Restitution",
            'type': 'ir.actions.act_window',
            'res_model': 'proloc.return.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_view_invoice(self):
        """Ouvre la facture liée dans le module Facturation standard."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Facture de Location',
            'res_model': 'account.move',
            'res_id': self.invoice_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def _create_rental_invoice(self):
        """Crée une facture brouillon dans le module Facturation standard Odoo."""
        self.ensure_one()
        # Chercher un compte de revenus dans le plan comptable
        account = self.env['account.account'].search([
            ('account_type', 'in', ['income', 'income_other']),
            ('company_id', '=', self.env.company.id),
            ('deprecated', '=', False),
        ], limit=1)
        if not account:
            raise UserError(
                "Aucun compte de produits (revenus) trouvé dans le plan comptable. "
                "Veuillez configurer la Facturation avant de générer une facture."
            )

        invoice_lines = []
        for line in self.rental_line_ids:
            invoice_lines.append((0, 0, {
                'name': (
                    f"Location — {line.equipment_id.name}"
                    f" × {line.quantity} unité(s)"
                    f" × {line.duration_days} jour(s)"
                ),
                'quantity': line.quantity,
                'price_unit': line.price_unit * line.duration_days,
                'account_id': account.id,
            }))

        return self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.client_id.id,
            'invoice_date': fields.Date.today(),
            'ref': self.name,
            'invoice_line_ids': invoice_lines,
        })


class ProlocRentalLine(models.Model):
    """Ligne d'un contrat : un outil + une quantité + une durée + un tarif (avec remise B2B)."""
    _name = 'proloc.rental.line'
    _description = "Ligne de Matériel Loué"

    order_id = fields.Many2one('proloc.rental.order', string='Contrat Parent', ondelete='cascade')
    equipment_id = fields.Many2one('proloc.equipment', string='Outil / Machine', required=True)
    quantity = fields.Integer(string='Quantité (unités)', default=1)
    duration_days = fields.Integer(string='Durée (Jours)', default=1)
    price_unit = fields.Float(string='Prix journalier (DH)')
    price_subtotal = fields.Float(string='Sous-total (DH)', compute='_compute_subtotal', store=True)

    @api.onchange('equipment_id')
    def _onchange_equipment_id(self):
        """Pré-remplit le prix avec remise B2B automatique de 10 %."""
        if self.equipment_id:
            base_rate = self.equipment_id.daily_rate
            client = self.order_id.client_id
            if client and client.is_company:
                self.price_unit = base_rate * 0.90
            else:
                self.price_unit = base_rate

    @api.depends('quantity', 'duration_days', 'price_unit')
    def _compute_subtotal(self):
        for line in self:
            line.price_subtotal = line.quantity * line.duration_days * line.price_unit
