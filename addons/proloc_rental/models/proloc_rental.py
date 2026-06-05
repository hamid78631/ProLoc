from odoo import models, fields, api
from odoo.exceptions import ValidationError

class ProlocEquipment(models.Model):
    _name = 'proloc.equipment'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = "Équipement Professionnel"

    name = fields.Char(string='Désignation', required=True, tracking=True)
    serial_number = fields.Char(string='Numéro de série', required=True)
    category_id = fields.Many2one('product.category', string='Catégorie', required=True)
    daily_rate = fields.Float(string='Tarif Journalier (DH)', required=True)
    caution_required = fields.Float(string='Montant Caution (DH)', default=0.0)
    status = fields.Selection([
        ('available', 'Disponible'),
        ('rented', 'Loué'),
        ('maintenance', 'En Maintenance'),
        ('scrapped', 'Mis au rebut')
    ], string='Statut', default='available', tracking=True)


class ProlocRentalRequest(models.Model):
    _name = 'proloc.rental.request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = "Demande Initiale de Location"

    name = fields.Char(string='Référence Demande', required=True, copy=False, readonly=True, default=lambda self: 'DEM/' + fields.Date.today().strftime('%Y/%m/') + str(self.env['ir.sequence'].next_by_code('proloc.rental.request') or '001'))
    client_id = fields.Many2one('res.partner', string='Client', required=True)
    date_request = fields.Date(string='Date de Demande', default=fields.Date.today)
    state = fields.Selection([
        ('draft', 'Brouillon'),
        ('verified', 'Vérifié'),
        ('rejected', 'Refusé'),
        ('converted', 'Converti en contrat')
    ], string='État', default='draft', tracking=True)

    def action_verify_availability(self):
        self.write({'state': 'verified'})

    def action_reject(self):
        self.write({'state': 'rejected'})

    def action_convert_to_order(self):
        """ Convertit la demande validée en un contrat de location officiel """
        self.ensure_one()
        self.write({'state': 'converted'})
        
        # Création automatique du contrat en base de données
        order = self.env['proloc.rental.order'].create({
            'client_id': self.client_id.id,
            'request_id': self.id,
            'date_start': fields.Date.today(),
        })
        
        # Action Odoo pour rediriger l'utilisateur vers la vue formulaire du contrat créé
        return {
            'name': 'Contrat généré',
            'type': 'ir.actions.act_window',
            'res_model': 'proloc.rental.order',
            'res_id': order.id,
            'view_mode': 'form',
            'target': 'current',
        }


class ProlocRentalOrder(models.Model):
    _name = 'proloc.rental.order'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = "Contrat de Location"

    name = fields.Char(string='Numéro de Contrat', required=True, copy=False, readonly=True, default=lambda self: 'CONTRAT/' + fields.Date.today().strftime('%Y/') + str(self.env['ir.sequence'].next_by_code('proloc.rental.order') or '001'))
    client_id = fields.Many2one('res.partner', string='Client', required=True)
    request_id = fields.Many2one('proloc.rental.request', string='Demande d\'origine')
    date_start = fields.Date(string='Date Début', required=True, default=fields.Date.today)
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
        ('done', 'Terminé')
    ], string='État', default='draft', tracking=True)

    @api.constrains('date_start', 'date_end')
    def _check_rental_dates(self):
        for order in self:
            if order.date_start and order.date_end and order.date_end < order.date_start:
                raise ValidationError("La date de fin de location ne peut pas être antérieure à la date de début !")

    @api.depends('rental_line_ids.price_subtotal', 'rental_line_ids.equipment_id.caution_required')
    def _compute_totals(self):
        for order in self:
            order.total_rental_cost = sum(line.price_subtotal for line in order.rental_line_ids)
            order.total_caution = sum(line.equipment_id.caution_required for line in order.rental_line_ids if line.equipment_id)

    def action_send_quotation(self):
        self.write({'state': 'sent'})

    def action_confirm_deposit(self):
        self.write({'state': 'confirmed'})

    def action_pickup_equipment(self):
        self.ensure_one()
        self.write({'state': 'active'})
        for line in self.rental_line_ids:
            if line.equipment_id.status != 'available':
                raise ValidationError(f"L'outil {line.equipment_id.name} n'est plus disponible !")
            line.equipment_id.write({'status': 'rented'})

    def action_return_equipment(self):
        """ Réception du matériel : libère les outils et passe à l'état restitué """
        self.ensure_one()
        self.write({'state': 'returned'})
        for line in self.rental_line_ids:
            if line.equipment_id:
                line.equipment_id.write({'status': 'available'})


class ProlocRentalLine(models.Model):
    _name = 'proloc.rental.line'
    _description = "Ligne de Matériel Loué"

    order_id = fields.Many2one('proloc.rental.order', string='Contrat Parent', ondelete='cascade')
    equipment_id = fields.Many2one('proloc.equipment', string='Outil / Machine', required=True)
    duration_days = fields.Integer(string='Durée (Jours)', default=1)
    price_unit = fields.Float(string='Prix journalier (DH)')
    price_subtotal = fields.Float(string='Sous-total (DH)', compute='_compute_subtotal', store=True)

    @api.onchange('equipment_id')
    def _onchange_equipment_id(self):
        if self.equipment_id:
            base_rate = self.equipment_id.daily_rate
            client = self.order_id.client_id
            if client and client.is_company:
                self.price_unit = base_rate * 0.90  # Remise 10% B2B automatique
            else:
                self.price_unit = base_rate

    @api.depends('duration_days', 'price_unit')
    def _compute_subtotal(self):
        for line in self:
            line.price_subtotal = line.duration_days * line.price_unit


class ProlocMaintenanceTicket(models.Model):
    _name = 'proloc.maintenance.ticket'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = "Ticket de Maintenance"

    name = fields.Char(string='N° Ticket', required=True, copy=False, readonly=True, default=lambda self: 'TK-MAINT/' + fields.Date.today().strftime('%Y/') + str(self.env['ir.sequence'].next_by_code('proloc.maintenance.ticket') or '001'))
    equipment_id = fields.Many2one('proloc.equipment', string='Machine concernée', required=True)
    trigger_type = fields.Selection([
        ('periodic', 'Contrôle périodique'),
        ('rental_damage', 'Panne pendant location'),
        ('return_check', 'Retour atelier abîmé')
    ], string='Déclenchement', required=True)
    technician_id = fields.Many2one('res.users', string='Technicien assigné', default=lambda self: self.env.user, tracking=True)
    description = fields.Text(string='Description de la panne')
    state = fields.Selection([
        ('draft', 'Détecté / Nouveau'),
        ('assigned', 'Technicien Assigné'),
        ('testing', 'En cours de Test'),
        ('done', 'Réparé & Remis en service')
    ], string='État', default='draft', tracking=True)

    @api.model
    def create(self, vals):
        ticket = super(ProlocMaintenanceTicket, self).create(vals)
        if ticket.equipment_id:
            ticket.equipment_id.write({'status': 'maintenance'})
        return ticket

    def action_assign_tech(self):
        self.write({'state': 'assigned'})

    def action_test_functionality(self):
        self.write({'state': 'testing'})

    def action_validate_and_release(self):
        self.ensure_one()
        self.write({'state': 'done'})
        if self.equipment_id:
            self.equipment_id.write({'status': 'available'})


class ProlocDamageReport(models.Model):
    _name = 'proloc.damage.report'
    _description = "Constat de Dommages"

    name = fields.Char(string='Référence Constat', required=True, copy=False, readonly=True, default=lambda self: 'RPT-DOM/' + fields.Date.today().strftime('%Y/') + str(self.env['ir.sequence'].next_by_code('proloc.damage.report') or '001'))
    rental_order_id = fields.Many2one('proloc.rental.order', string='Contrat d\'origine', required=True)
    equipment_id = fields.Many2one('proloc.equipment', string='Outil endommagé', required=True)
    damage_description = fields.Text(string='Description des dégâts', required=True)
    estimated_repair_cost = fields.Float(string='Frais de réparation estimés (DH)')
    action_taken = fields.Selection([
        ('none', 'En attente d\'arbitrage'),
        ('send_maintenance', 'Envoyé au pôle maintenance')
    ], string='Action décidée', default='none')

    def action_trigger_maintenance(self):
        self.ensure_one()
        self.write({'action_taken': 'send_maintenance'})
        self.env['proloc.maintenance.ticket'].create({
            'equipment_id': self.equipment_id.id,
            'trigger_type': 'rental_damage',
            'description': f"Dégâts constatés via {self.name}. Description : {self.damage_description}",
        })