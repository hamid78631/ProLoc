# -*- coding: utf-8 -*-
from odoo import models, fields, api


class ProlocMaintenanceTicket(models.Model):
    _name = 'proloc.maintenance.ticket'
    _description = "Ticket de Maintenance d'Outils"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc, id desc'

    name = fields.Char(string="Réf Intervention", readonly=True, copy=False, default='Nouveau')
    equipment_id = fields.Many2one(
        'proloc.equipment', string="Équipement", required=True, tracking=True)

    # Nombre d'unités concernées par cette intervention
    quantity = fields.Integer(
        string="Nombre d'unités",
        default=1,
        help="Nombre d'unités de cet équipement envoyées en maintenance.",
    )

    # Type d'événement déclencheur (BPMN : Échéance préventive ou Anomalie signalée)
    trigger_type = fields.Selection([
        ('preventive', 'Échéance Préventive'),
        ('corrective', 'Anomalie Signalée'),
    ], string="Type d'alerte", required=True, default='corrective')

    description = fields.Text(string="Description de l'anomalie")
    technician_id = fields.Many2one('res.users', string="Technicien assigné", tracking=True)

    # États correspondants aux étapes du BPMN P2
    state = fields.Selection([
        ('draft', 'Fiche Créée'),
        ('evaluated', 'Évaluée (Diagnostic)'),
        ('assigned', 'Technicien Affecté'),
        ('testing', 'En cours de Test'),
        ('done', 'Remis en Service'),
        ('scrapped', 'Mis au rebut'),
    ], string="Statut Réparation", default='draft', tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'Nouveau') == 'Nouveau':
                seq = self.env['ir.sequence'].next_by_code('proloc.maintenance.ticket') or '0001'
                vals['name'] = f"TK-MAINT/{fields.Date.today().strftime('%Y')}/{seq}"
        return super().create(vals_list)
        # Le statut de l'équipement est recalculé automatiquement via _compute_quantities

    # Étape BPMN : Évaluer la fiche (équipement réparable)
    def action_evaluate(self):
        self.write({'state': 'evaluated'})

    # Étape BPMN : Mise au rebut définitive — retire les unités du parc
    def action_scrap(self):
        """Unités irréparables : les retire définitivement du parc total."""
        self.ensure_one()
        self.write({'state': 'scrapped'})
        new_qty = max(0, self.equipment_id.total_quantity - self.quantity)
        self.equipment_id.total_quantity = new_qty

    # Étape BPMN : Affecter technicien
    def action_assign_tech(self):
        self.write({'state': 'assigned'})

    # Étape BPMN : Tester fonctionnement
    def action_test_functionality(self):
        self.write({'state': 'testing'})

    # Étape BPMN : Valider remise en service
    def action_validate_and_release(self):
        """Remet les unités en service — le statut équipement se recalcule auto."""
        self.write({'state': 'done'})
