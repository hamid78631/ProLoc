# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import ValidationError, UserError


class ProlocDamageReport(models.Model):
    _name = 'proloc.damage.report'
    _description = 'Constat de Dommages Matériels'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc, id desc'

    name = fields.Char(string="N° Constat", readonly=True, copy=False, default='Nouveau')
    rental_order_id = fields.Many2one(
        'proloc.rental.order', string="Contrat Associé", required=True)
    equipment_id = fields.Many2one(
        'proloc.equipment', string="Outil Endommagé", required=True)

    damage_description = fields.Text(string="Description des Dégâts", required=True)
    estimated_repair_cost = fields.Float(
        string="Frais de réparation estimés (DH)", default=0.0)

    # === Deux actions indépendantes (AND gateway BPMN) ===
    # Réparation
    maintenance_ticket_id = fields.Many2one(
        'proloc.maintenance.ticket',
        string="Ticket Maintenance",
        readonly=True,
        copy=False,
        ondelete='set null',
    )
    # Facturation client
    repair_invoice_id = fields.Many2one(
        'account.move',
        string="Facture Réparation",
        readonly=True,
        copy=False,
        ondelete='set null',
    )

    # Statut calculé depuis les deux actions (remplace l'ancien Selection manuel)
    action_taken = fields.Selection([
        ('none', 'En attente'),
        ('maintenance_only', 'Envoyé en Réparation'),
        ('charged_only', 'Client Facturé'),
        ('both', 'Réparation + Facturation'),
        ('no_action', 'Usure normale — Aucune action'),
    ], string="Actions effectuées", compute='_compute_action_taken', store=True, tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'Nouveau') == 'Nouveau':
                seq = self.env['ir.sequence'].next_by_code('proloc.damage.report') or '0001'
                vals['name'] = f"RPT-DOM/{fields.Date.today().strftime('%Y')}/{seq}"
        return super().create(vals_list)

    @api.depends('maintenance_ticket_id', 'repair_invoice_id')
    def _compute_action_taken(self):
        for rec in self:
            has_maint = bool(rec.maintenance_ticket_id)
            has_invoice = bool(rec.repair_invoice_id)
            if has_maint and has_invoice:
                rec.action_taken = 'both'
            elif has_maint:
                rec.action_taken = 'maintenance_only'
            elif has_invoice:
                rec.action_taken = 'charged_only'
            else:
                rec.action_taken = 'none'

    def action_trigger_maintenance(self):
        """Crée un ticket de maintenance lié. Pont BPMN P1 → P2."""
        self.ensure_one()
        ticket = self.env['proloc.maintenance.ticket'].create({
            'equipment_id': self.equipment_id.id,
            'trigger_type': 'corrective',
            'quantity': 1,
            'description': (
                f"Dommage constaté au retour du contrat {self.rental_order_id.name}.\n"
                f"Dégâts : {self.damage_description}"
            ),
        })
        self.maintenance_ticket_id = ticket

    def action_charge_client(self):
        """Crée une facture au client pour les frais de réparation."""
        self.ensure_one()
        if not self.estimated_repair_cost:
            raise ValidationError(
                "Veuillez saisir un montant de réparation estimé avant de facturer."
            )
        account = self.env['account.account'].search([
            ('account_type', 'in', ['income', 'income_other']),
            ('company_id', '=', self.env.company.id),
            ('deprecated', '=', False),
        ], limit=1)
        if not account:
            raise UserError(
                "Aucun compte de revenus trouvé. "
                "Veuillez configurer le plan comptable dans Facturation."
            )
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.rental_order_id.client_id.id,
            'invoice_date': fields.Date.today(),
            'ref': f"Réparation — {self.name}",
            'invoice_line_ids': [(0, 0, {
                'name': (
                    f"Frais de réparation — {self.equipment_id.name}\n"
                    f"Contrat : {self.rental_order_id.name}"
                ),
                'quantity': 1,
                'price_unit': self.estimated_repair_cost,
                'account_id': account.id,
            })],
        })
        self.repair_invoice_id = invoice

    def action_view_maintenance_ticket(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Ticket Maintenance',
            'res_model': 'proloc.maintenance.ticket',
            'res_id': self.maintenance_ticket_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_repair_invoice(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Facture Réparation',
            'res_model': 'account.move',
            'res_id': self.repair_invoice_id.id,
            'view_mode': 'form',
            'target': 'current',
        }
