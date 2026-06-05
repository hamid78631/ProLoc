# -*- coding: utf-8 -*-
from odoo import models, fields, api

class ProlocDamageReport(models.Model):
    _name = 'proloc.damage.report'
    _description = 'Constat de Dommages Matériels'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string="N° Constat", readonly=True, default='Nouveau')
    rental_order_id = fields.Many2one('proloc.rental.order', string="Contrat Associé", required=True)
    equipment_id = fields.Many2one('proloc.equipment', string="Outil Endommagé", required=True)
    
    damage_description = fields.Text(string="Description des Dégâts", required=True)
    estimated_repair_cost = fields.Float(string="Frais de réparation estimés (DH)", default=0.0)
    
    action_taken = fields.Selection([
        ('none', 'Aucune (Usure normale)'),
        ('charge_client', 'Facturer sur Caution'),
        ('send_maintenance', 'Envoyer en Maintenance')
    ], string="Action décidée", default='none', tracking=True)

    def action_trigger_maintenance(self):
        self.write({'action_taken': 'send_maintenance'})
        # Génère automatiquement un ticket de maintenance lié à l'outil en panne
        self.env['proloc.maintenance.ticket'].create({
            'equipment_id': self.equipment_id.id,
            'trigger_type': 'corrective',
            'description': f"Dommage constaté au retour de la location {self.rental_order_id.name}. Dégâts : {self.damage_description}"
        })