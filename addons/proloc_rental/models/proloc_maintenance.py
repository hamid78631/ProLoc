# -*- coding: utf-8 -*-
from odoo import models, fields, api

class ProlocMaintenanceTicket(models.Model):
    _name = 'proloc.maintenance.ticket'
    _description = "Ticket de Maintenance d'Outils"
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string="Réf Intervention", readonly=True, default='Nouveau')
    equipment_id = fields.Many2one('proloc.equipment', string="Équipement", required=True, tracking=True)
    
    # Type d'événement déclencheur (BPMN : Échéance préventive ou Anomalie signalée)
    trigger_type = fields.Selection([
        ('preventive', 'Échéance Préventive'),
        ('corrective', 'Anomalie Signalée')
    ], string="Type d'alerte", required=True, default='corrective')
    
    description = fields.Text(string="Description de l'anomalie")
    technician_id = fields.Many2one('res.users', string="Technicien assigné", tracking=True)

    # États correspondants aux étapes de ton diagramme BPMN
    state = fields.Selection([
        ('draft', 'Fiche Créée'),
        ('evaluated', 'Évaluée (Diagnostic)'),
        ('assigned', 'Technicien Affecté'),
        ('testing', 'En cours de Test'),
        ('done', 'Remis en Service'),
        ('scrapped', 'Mis au rebut')
    ], string="Statut Réparation", default='draft', tracking=True)

    # Étape BPMN : Évaluer la fiche
    def action_evaluate(self, repairable=True):
        if not repairable:
            self.write({'state': 'scrapped'})
            self.equipment_id.status = 'scrapped'  # Outil déclassé
        else:
            self.write({'state': 'evaluated'})

    # Étape BPMN : Affecter technicien
    def action_assign_tech(self):
        self.write({'state': 'assigned'})
        self.equipment_id.status = 'maintenance'

    # Étape BPMN : Tester fonctionnement
    def action_test_functionality(self):
        self.write({'state': 'testing'})

    # Étape BPMN : Valider remise en service -> Remettre outil en service
    def action_validate_and_release(self):
        self.write({'state': 'done'})
        self.equipment_id.status = 'available'  # Outil opérationnel