# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError


class ProlocReturnWizard(models.TransientModel):
    """Assistant d'inspection à la restitution.

    S'ouvre depuis le contrat de location (état 'active'). Pour chaque outil
    retourné, le conseiller indique si l'équipement est endommagé et saisit
    le coût de réparation estimé. En confirmant :
      - Un ticket de maintenance est créé par outil défectueux.
      - Une facture de dédommagement séparée est générée par outil défectueux.
      - Un constat de dommage (proloc.damage.report) est enregistré.
      - La facture de location principale est confirmée (postée).
      - Le parc se met à jour automatiquement via les champs calculés.
    """
    _name = 'proloc.return.wizard'
    _description = "Assistant d'Inspection à la Restitution"

    order_id = fields.Many2one(
        'proloc.rental.order', string='Contrat', required=True, readonly=True)
    client_id = fields.Many2one(
        related='order_id.client_id', string='Client', readonly=True)
    line_ids = fields.One2many(
        'proloc.return.wizard.line', 'wizard_id', string='Équipements à inspecter')

    def _get_income_account(self):
        return self.env['account.account'].search([
            ('account_type', 'in', ['income', 'income_other']),
            ('company_id', '=', self.env.company.id),
            ('deprecated', '=', False),
        ], limit=1)

    def action_confirm_return(self):
        """Valide la restitution : crée tickets, factures, constats, puis clôture."""
        self.ensure_one()
        order = self.order_id
        defective_lines = self.line_ids.filtered(
            lambda l: l.is_defective and l.defective_quantity > 0
        )

        for line in defective_lines:
            # 1. Ticket de maintenance
            ticket = self.env['proloc.maintenance.ticket'].create({
                'equipment_id': line.equipment_id.id,
                'trigger_type': line.trigger_type,
                'quantity': line.defective_quantity,
                'description': line.damage_description or '/',
            })

            # 2. Facture de dédommagement (si coût renseigné)
            repair_invoice = False
            if line.repair_cost > 0:
                account = self._get_income_account()
                if not account:
                    raise UserError(
                        "Aucun compte de revenus configuré dans le plan comptable. "
                        "Veuillez paramétrer la Facturation."
                    )
                repair_invoice = self.env['account.move'].create({
                    'move_type': 'out_invoice',
                    'partner_id': order.client_id.id,
                    'invoice_date': fields.Date.today(),
                    'ref': f"Dédommagement — {order.name}",
                    'invoice_line_ids': [(0, 0, {
                        'name': (
                            f"Dédommagement matériel — {line.equipment_id.name}"
                            f" ({line.defective_quantity} unité(s))\n"
                            f"{line.damage_description or ''}"
                        ),
                        'quantity': 1,
                        'price_unit': line.repair_cost,
                        'account_id': account.id,
                    })],
                })

            # 3. Constat de dommage (traçabilité complète)
            damage_vals = {
                'rental_order_id': order.id,
                'equipment_id': line.equipment_id.id,
                'damage_description': line.damage_description or '/',
                'estimated_repair_cost': line.repair_cost,
                'maintenance_ticket_id': ticket.id,
            }
            if repair_invoice:
                damage_vals['repair_invoice_id'] = repair_invoice.id
            self.env['proloc.damage.report'].create(damage_vals)

        # 4. Confirmer la facture de location principale
        if order.invoice_id and order.invoice_id.state == 'draft':
            order.invoice_id.action_post()

        # 5. Marquer le contrat comme "Matériel Retourné"
        order.write({'state': 'returned'})

        # Retourner sur le contrat
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'proloc.rental.order',
            'res_id': order.id,
            'view_mode': 'form',
            'target': 'current',
        }


class ProlocReturnWizardLine(models.TransientModel):
    """Ligne d'inspection d'un équipement retourné."""
    _name = 'proloc.return.wizard.line'
    _description = "Ligne d'Inspection de Restitution"

    wizard_id = fields.Many2one('proloc.return.wizard', ondelete='cascade')
    equipment_id = fields.Many2one('proloc.equipment', string="Outil", readonly=True)
    quantity_rented = fields.Integer(string="Qté louée", readonly=True)

    # Résultat de l'inspection
    is_defective = fields.Boolean(string="Défectueux ?", default=False)
    defective_quantity = fields.Integer(
        string="Qté endommagée",
        default=0,
        help="Nombre d'unités endommagées parmi celles retournées.",
    )
    trigger_type = fields.Selection([
        ('corrective', 'Anomalie / Casse'),
        ('preventive', 'Usure normale / Préventif'),
    ], string="Type de maintenance", default='corrective')
    damage_description = fields.Text(string="Description des dégâts")
    repair_cost = fields.Float(string="Coût de réparation estimé (DH)")

    @api.onchange('is_defective')
    def _onchange_is_defective(self):
        if not self.is_defective:
            self.defective_quantity = 0
            self.repair_cost = 0.0
            self.damage_description = False
        else:
            self.defective_quantity = 1
