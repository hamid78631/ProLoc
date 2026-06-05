
from odoo import models, fields, api

class ProlocEquipment(models.Model):
    _name = 'proloc.equipment'
    _description = 'Équipement de Location ProLoc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string="Désignation / Modèle", required=True, tracking=True)
    serial_number = fields.Char(string="Numéro de série", required=True)
    
    # catégorie d'équpement
    category_id = fields.Many2one(
        'product.category', 
        string="Catégorie d'équipement", 
        required=True
    )
    
    # Tarification et Caution
    daily_rate = fields.Float(string="Tarif Journalier (DH)", required=True, default=0.0)
    caution_required = fields.Float(string="Montant de la Caution (DH)", required=True, default=0.0)
    
    # État de disponibilité de l'outil
    status = fields.Selection([
        ('available', 'Disponible'),
        ('rented', 'En cours de location'),
        ('maintenance', 'En maintenance'),
        ('scrapped', 'Mis au rebut')
    ], string="Statut de l'appareil", default='available', tracking=True)