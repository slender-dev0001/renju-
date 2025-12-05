import discord
from discord.ext import commands
from discord.ui import Modal, TextInput, View, Button
import asyncio
from datetime import datetime, timedelta
import json
import os
import sys

intents = discord.Intents.all()
bot = commands.Bot(command_prefix='!', intents=intents, help_command=None)

# fichier .json pour stocker les données
DATA_DIR = os.path.dirname(__file__) or "."
TICKETS_FILE = os.path.join(DATA_DIR, "tickets.json")
ROLES_FILE = os.path.join(DATA_DIR, "roleselectors.json")
NOTIFICATIONS_FILE = os.path.join(DATA_DIR, "notifications.json")
FORMS_FILE = os.path.join(DATA_DIR, "forms.json")

#lecture fichier json
def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

# ecriture fichier json
def save_json(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print("Erreur sauvegarde JSON:", e)

# charger les données existantes
tickets = load_json(TICKETS_FILE, {})
roleselectors = load_json(ROLES_FILE, {})
notifications = load_json(NOTIFICATIONS_FILE, {})
forms_data = load_json(FORMS_FILE, {})

# ============= SYSTÈME DE FORMULAIRES =============

class FormModal(Modal):
    def __init__(self, form_config: dict, channel_id: int, field_start: int = 0, previous_responses: dict = None):
        # Permettre plusieurs modals en cascade
        fields_slice = form_config['fields'][field_start:field_start+5]
        super().__init__(title=f"{form_config['title']} ({field_start//5 + 1})")
        self.channel_id = channel_id
        self.form_config = form_config
        self.field_start = field_start
        self.all_responses = previous_responses or {}
        
        for i, field in enumerate(fields_slice):
            text_input = TextInput(
                label=field['label'],
                placeholder=field.get('placeholder', ''),
                required=field.get('required', True),
                style=discord.TextStyle.long if field.get('long', False) else discord.TextStyle.short,
                max_length=field.get('max_length', 1024)
            )
            self.add_item(text_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        # Stocker les réponses actuelles
        responses = dict(self.all_responses)
        fields_slice = self.form_config['fields'][self.field_start:self.field_start+5]
        
        for i, child in enumerate(self.children):
            if isinstance(child, TextInput):
                responses[self.field_start + i] = {
                    "label": fields_slice[i]['label'],
                    "value": child.value or "*(Pas de réponse)*"
                }
        
        # Vérifier s'il y a d'autres champs
        next_start = self.field_start + 5
        if next_start < len(self.form_config['fields']):
            # Il y a d'autres champs, afficher le modal suivant
            current_page = self.field_start // 5 + 1
            total_pages = (len(self.form_config['fields']) + 4) // 5
            
            await interaction.response.send_message(
                f"✅ Page {current_page}/{total_pages} complétée ! Veuillez remplir le formulaire suivant...",
                ephemeral=True
            )
            
            # Créer un nouveau modal pour les champs restants
            next_modal = FormModal(self.form_config, self.channel_id, next_start, responses)
            # Ajouter un petit délai pour garantir la stabilité
            await asyncio.sleep(0.5)
            await interaction.followup.send_modal(next_modal)
        else:
            # C'est le dernier modal, créer l'embed final
            embed = discord.Embed(
                title=f"📋 {self.form_config['title']}",
                color=discord.Color.blue(),
                timestamp=discord.utils.utcnow()
            )
            
            embed.set_author(
                name=interaction.user.display_name,
                icon_url=interaction.user.display_avatar.url
            )
            
            # Afficher toutes les réponses dans l'ordre
            for idx in sorted(responses.keys()):
                embed.add_field(
                    name=responses[idx]['label'],
                    value=responses[idx]['value'],
                    inline=False
                )
            
            embed.set_footer(text=f"ID: {interaction.user.id}")
            
            # Envoyer dans le canal configuré
            channel = interaction.guild.get_channel(self.channel_id)
            if channel:
                await channel.send(embed=embed)
                total_pages = (len(self.form_config['fields']) + 4) // 5
                await interaction.response.send_message(
                    f"✅ Formulaire complété et envoyé avec succès ! ({total_pages} pages)",
                    ephemeral=True
                )
            else:
                await interaction.response.send_message(
                    "❌ Erreur: Canal de destination introuvable.",
                    ephemeral=True
                )

class FormButton(View):
    def __init__(self, form_config: dict, channel_id: int):
        super().__init__(timeout=None)
        self.form_config = form_config
        self.channel_id = channel_id
        
        button = Button(
            label=form_config.get('button_label', 'Remplir le formulaire'),
            style=discord.ButtonStyle.primary,
            emoji=form_config.get('button_emoji', '📝'),
            custom_id=f"form_{form_config.get('id', 'default')}"
        )
        button.callback = self.button_callback
        self.add_item(button)
    
    async def button_callback(self, interaction: discord.Interaction):
        modal = FormModal(self.form_config, self.channel_id, 0)
        await interaction.response.send_modal(modal)

@bot.group(name='form', invoke_without_command=True)
async def form(ctx):
    """Groupe de commandes pour les formulaires"""
    if ctx.invoked_subcommand is None:
        await ctx.send("❌ Utilisez `!form help` ou une sous-commande valide.")

@form.command(name="create")
async def form_create(ctx, nom: str, channel: discord.TextChannel):
    """Créer un formulaire en mode interactif"""
    if nom in forms_data:
        await ctx.send(f"❌ Un formulaire nommé `{nom}` existe déjà !")
        return
    
    await ctx.send(f"📝 **Création du formulaire `{nom}`**\n\nÉtape 1/3: Quel est le titre du formulaire ?")
    
    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel
    
    try:
        # Titre
        msg = await bot.wait_for('message', check=check, timeout=60.0)
        title = msg.content
        
        # Description
        await ctx.send("Étape 2/3: Quelle est la description du formulaire ? (ou `skip` pour passer)")
        msg = await bot.wait_for('message', check=check, timeout=60.0)
        description = msg.content if msg.content.lower() != "skip" else "Cliquez sur le bouton ci-dessous pour remplir le formulaire."
        
        # Champs
        await ctx.send("Étape 3/3: Combien de champs voulez-vous ? (1-50)")
        msg = await bot.wait_for('message', check=check, timeout=60.0)
        num_fields = int(msg.content)
        
        if num_fields < 1 or num_fields > 50:
            await ctx.send("❌ Le nombre de champs doit être entre 1 et 50 !")
            return
        
        fields = []
        for i in range(num_fields):
            await ctx.send(f"**Champ {i+1}/{num_fields}**\nNom du champ :")
            msg = await bot.wait_for('message', check=check, timeout=60.0)
            field_label = msg.content
            
            await ctx.send("Ce champ est-il obligatoire ? (oui/non)")
            msg = await bot.wait_for('message', check=check, timeout=60.0)
            required = msg.content.lower() in ['oui', 'o', 'yes', 'y']
            
            await ctx.send("Texte long ou court ? (long/court)")
            msg = await bot.wait_for('message', check=check, timeout=60.0)
            long = msg.content.lower() in ['long', 'l']
            
            fields.append({
                "label": field_label,
                "required": required,
                "long": long,
                "placeholder": "",
                "max_length": 1024
            })
        
        form_config = {
            "id": nom,
            "title": title,
            "description": description,
            "channel_id": channel.id,
            "button_label": "Remplir le formulaire",
            "button_emoji": "📝",
            "fields": fields
        }
        
        forms_data[nom] = form_config
        save_json(FORMS_FILE, forms_data)
        
        await ctx.send(f"✅ Formulaire `{nom}` créé avec **{num_fields} champs** ! Utilisez `!form send {nom}` pour l'envoyer.")
        
    except asyncio.TimeoutError:
        await ctx.send("❌ Temps écoulé, création annulée.")
    except ValueError:
        await ctx.send("❌ Valeur invalide, création annulée.")

@form.command(name="createjson")
async def form_createjson(ctx, nom: str, channel: discord.TextChannel, *, config: str):
    """Créer un formulaire avec configuration JSON (illimité de champs)"""
    if nom in forms_data:
        await ctx.send(f"❌ Un formulaire nommé `{nom}` existe déjà !")
        return
    
    try:
        config = config.strip()
        if config.startswith("```"):
            config = config.split("```")[1]
            if config.startswith("json"):
                config = config[4:]
        config = config.strip()
        
        form_config = json.loads(config)
        
        if 'title' not in form_config or 'fields' not in form_config:
            await ctx.send("❌ Configuration invalide. Vous devez fournir 'title' et 'fields'.")
            return
        
        if len(form_config['fields']) > 50:
            await ctx.send("❌ Maximum 50 champs par formulaire.")
            return
        
        form_config['id'] = nom
        form_config['channel_id'] = channel.id
        if 'description' not in form_config:
            form_config['description'] = "Cliquez sur le bouton ci-dessous pour remplir le formulaire."
        if 'button_label' not in form_config:
            form_config['button_label'] = "Remplir le formulaire"
        if 'button_emoji' not in form_config:
            form_config['button_emoji'] = "📝"
        
        forms_data[nom] = form_config
        save_json(FORMS_FILE, forms_data)
        
        num_pages = (len(form_config['fields']) + 4) // 5
        await ctx.send(f"✅ Formulaire `{nom}` créé avec **{len(form_config['fields'])} champs** sur **{num_pages} page(s)** ! Utilisez `!form send {nom}` pour l'envoyer.")
        
    except json.JSONDecodeError:
        await ctx.send("❌ JSON invalide. Vérifiez votre configuration avec `!form template`.")
    except Exception as e:
        await ctx.send(f"❌ Erreur: {str(e)}")

@form.command(name="send")
@commands.has_permissions(administrator=True)
async def form_send(ctx, nom: str):
    """Envoyer un formulaire créé"""
    if nom not in forms_data:
        await ctx.send(f"❌ Le formulaire `{nom}` n'existe pas !")
        return
    
    form_config = forms_data[nom]
    embed = discord.Embed(
        title=form_config['title'],
        description=form_config['description'],
        color=discord.Color.blue()
    )
    
    view = FormButton(form_config, form_config['channel_id'])
    await ctx.send(embed=embed, view=view)
    await ctx.send(f"✅ Formulaire `{nom}` envoyé !")

@form.command(name="list")
async def form_list(ctx):
    """Lister tous les formulaires"""
    if not forms_data:
        await ctx.send("❌ Aucun formulaire créé.")
        return
    
    embed = discord.Embed(
        title="📋 Formulaires disponibles",
        color=discord.Color.blue()
    )
    
    for nom, config in forms_data.items():
        num_fields = len(config['fields'])
        num_pages = (num_fields + 4) // 5
        embed.add_field(
            name=f"• {config['title']}",
            value=f"ID: `{nom}` | {num_fields} champs ({num_pages} page(s))",
            inline=False
        )
    
    await ctx.send(embed=embed)

@form.command(name="delete")
@commands.has_permissions(administrator=True)
async def form_delete(ctx, nom: str):
    """Supprimer un formulaire"""
    if nom not in forms_data:
        await ctx.send(f"❌ Le formulaire `{nom}` n'existe pas !")
        return
    
    del forms_data[nom]
    save_json(FORMS_FILE, forms_data)
    await ctx.send(f"✅ Formulaire `{nom}` supprimé !")

@form.command(name="template")
async def form_template(ctx):
    """Afficher un exemple de configuration JSON avec plusieurs champs"""
    template = {
        "title": "Candidature Staff",
        "description": "Postulez pour rejoindre notre équipe ! Ce formulaire compte 8 champs.",
        "button_label": "Postuler",
        "button_emoji": "✉️",
        "fields": [
            {
                "label": "Prénom et âge",
                "placeholder": "Ex: Jean, 20 ans",
                "required": True,
                "long": False,
                "max_length": 100
            },
            {
                "label": "Pseudo Discord",
                "placeholder": "Votre pseudo exact",
                "required": True,
                "long": False,
                "max_length": 100
            },
            {
                "label": "Motivation",
                "placeholder": "Pourquoi voulez-vous rejoindre l'équipe ?",
                "required": True,
                "long": True,
                "max_length": 1024
            },
            {
                "label": "Expérience modération",
                "placeholder": "Avez-vous une expérience de modération ?",
                "required": False,
                "long": True,
                "max_length": 1024
            },
            {
                "label": "Disponibilité",
                "placeholder": "Combien d'heures par semaine ?",
                "required": True,
                "long": False,
                "max_length": 100
            },
            {
                "label": "Points forts",
                "placeholder": "Listez vos qualités principales",
                "required": True,
                "long": True,
                "max_length": 1024
            },
            {
                "label": "Gestion des conflits",
                "placeholder": "Comment géreriez-vous un conflit ?",
                "required": True,
                "long": True,
                "max_length": 1024
            },
            {
                "label": "Questions supplémentaires",
                "placeholder": "Quelque chose à ajouter ?",
                "required": False,
                "long": True,
                "max_length": 1024
            }
        ]
    }
    
    template_str = json.dumps(template, indent=2, ensure_ascii=False)
    
    embed = discord.Embed(
        title="📝 Template de configuration",
        description="Voici un exemple avec **8 champs** (affichés sur 2 pages) :\n*(Max 5 champs par modal Discord)*",
        color=discord.Color.blue()
    )
    
    embed.add_field(
        name="Configuration:",
        value=f"```json\n{template_str}\n```",
        inline=False
    )
    
    embed.add_field(
        name="Utilisation:",
        value=f"```!form createjson candidature #candidatures <json>```",
        inline=False
    )
    
    embed.add_field(
        name="Options des champs:",
        value=(
            "• **label**: Titre du champ (obligatoire)\n"
            "• **placeholder**: Texte d'exemple (optionnel)\n"
            "• **required**: true/false (défaut: true)\n"
            "• **long**: true pour texte long, false pour court (défaut: false)\n"
            "• **max_length**: Nombre max de caractères (défaut: 1024)"
        ),
        inline=False
    )
    
    embed.add_field(
        name="💡 Info importante:",
        value="Discord limite à **5 champs par modal**. Si vous mettez plus de 5 champs, l'utilisateur verra plusieurs pages automatiquement !",
        inline=False
    )
    
    await ctx.send(embed=embed)

# ...existing code...

renju_responses = {}

class RenjuModal1(Modal):
    def __init__(self, user_id: int, channel_id: int, guild: discord.Guild):
        super().__init__(title="Formulaire RENJU - Page 1/3")
        self.user_id = user_id
        self.channel_id = channel_id
        self.guild = guild
        
        fields_config = [
            {"label": "Pseudo Discord ?", "placeholder": "", "long": False},
            {"label": "Pseudo IG ?", "placeholder": "", "long": False},
            {"label": "Présentation IRL (confidentialité)", "placeholder": "", "long": True},
            {"label": "Votre âge ?", "placeholder": "", "long": False},
            {"label": "Vos défauts IRL (125 min)", "placeholder": "", "long": True},
        ]
        
        for field in fields_config:
            text_input = TextInput(
                label=field['label'],
                placeholder=field['placeholder'],
                required=True,
                style=discord.TextStyle.long if field['long'] else discord.TextStyle.short,
                max_length=1024
            )
            self.add_item(text_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        if self.user_id not in renju_responses:
            renju_responses[self.user_id] = {}
        
        fields_config = ["Pseudo Discord ?", "Pseudo IG ?", "Présentation IRL (confidentialité)", "Votre âge ?", "Vos défauts IRL (125 min)"]
        for i, child in enumerate(self.children):
            if isinstance(child, TextInput):
                renju_responses[self.user_id][i] = {"label": fields_config[i], "value": child.value or "*(Pas de réponse)*"}
        
        view = RenjuContinueView(self.user_id, self.channel_id, self.guild, 2)
        await interaction.response.send_message(
            "✅ Page 1/3 complétée ! Cliquez ci-dessous pour continuer...",
            ephemeral=True,
            view=view
        )

class RenjuModal2(Modal):
    def __init__(self, user_id: int, channel_id: int, guild: discord.Guild):
        super().__init__(title="Formulaire RENJU - Page 2/3")
        self.user_id = user_id
        self.channel_id = channel_id
        self.guild = guild
        
        fields_config = [
            {"label": "Vos qualités IRL (125 min)", "placeholder": "", "long": True},
            {"label": "Présentation En Jeux", "placeholder": "", "long": True},
            {"label": "Domaine préféré en jeux ?", "placeholder": "", "long": True},
            {"label": "Temps de jeu/semaine Paladium ?", "placeholder": "", "long": True},
            {"label": "Avez-vous des palmarès ?", "placeholder": "", "long": False},
        ]
        
        for field in fields_config:
            text_input = TextInput(
                label=field['label'],
                placeholder=field['placeholder'],
                required=True,
                style=discord.TextStyle.long if field['long'] else discord.TextStyle.short,
                max_length=1024
            )
            self.add_item(text_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        if self.user_id not in renju_responses:
            renju_responses[self.user_id] = {}
        
        fields_config = ["Vos qualités IRL (125 min)", "Présentation En Jeux", "Domaine préféré en jeux ?", "Temps de jeu/semaine Paladium ?", "Avez-vous des palmarès ?"]
        for i, child in enumerate(self.children):
            if isinstance(child, TextInput):
                renju_responses[self.user_id][5 + i] = {"label": fields_config[i], "value": child.value or "*(Pas de réponse)*"}
        
        view = RenjuContinueView(self.user_id, self.channel_id, self.guild, 3)
        await interaction.response.send_message(
            "✅ Page 2/3 complétée ! Cliquez ci-dessous pour la dernière page...",
            ephemeral=True,
            view=view
        )

class RenjuModal3(Modal):
    def __init__(self, user_id: int, channel_id: int, guild: discord.Guild):
        super().__init__(title="Formulaire RENJU - Page 3/3")
        self.user_id = user_id
        self.channel_id = channel_id
        self.guild = guild
        
        fields_config = [
            {"label": "Pourquoi RENJU ? (125 min)", "placeholder": "", "long": True},
            {"label": "Factions précédentes ?", "placeholder": "", "long": True},
            {"label": "Qui t'a dirigé ici ?", "placeholder": "", "long": False},
            {"label": "Un mot pour la fin ?", "placeholder": "", "long": False},
        ]
        
        for field in fields_config:
            text_input = TextInput(
                label=field['label'],
                placeholder=field['placeholder'],
                required=field['label'] not in ["Qui t'a dirigé ici ?", "Un mot pour la fin ?"],
                style=discord.TextStyle.long if field['long'] else discord.TextStyle.short,
                max_length=1024
            )
            self.add_item(text_input)
    
    async def on_submit(self, interaction: discord.Interaction):
        if self.user_id not in renju_responses:
            renju_responses[self.user_id] = {}
        
        fields_config = ["Pourquoi RENJU ? (125 min)", "Factions précédentes ?", "Qui t'a dirigé ici ?", "Un mot pour la fin ?"]
        for i, child in enumerate(self.children):
            if isinstance(child, TextInput):
                renju_responses[self.user_id][10 + i] = {"label": fields_config[i], "value": child.value or "*(Pas de réponse)*"}
        
        embed = discord.Embed(
            title="📋 **Formulaire de candidature de la RENJU**",
            color=discord.Color.red(),
            timestamp=discord.utils.utcnow()
        )
        
        embed.set_author(
            name=interaction.user.display_name,
            icon_url=interaction.user.display_avatar.url
        )
        
        for idx in sorted(renju_responses[self.user_id].keys()):
            embed.add_field(
                name=renju_responses[self.user_id][idx]['label'],
                value=renju_responses[self.user_id][idx]['value'],
                inline=False
            )
        
        embed.set_footer(text=f"ID: {interaction.user.id}")
        
        channel = self.guild.get_channel(self.channel_id)
        if channel:
            await channel.send(embed=embed)
            await interaction.response.send_message(
                "✅ Formulaire complet envoyé avec succès ! Merci pour ta candidature !",
                ephemeral=True
            )
            if self.user_id in renju_responses:
                del renju_responses[self.user_id]
        else:
            await interaction.response.send_message(
                "❌ Erreur: Canal de destination introuvable.",
                ephemeral=True
            )

class RenjuContinueView(View):
    def __init__(self, user_id: int, channel_id: int, guild: discord.Guild, next_page: int):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.channel_id = channel_id
        self.guild = guild
        self.next_page = next_page
    
    @discord.ui.button(label="Continuer", style=discord.ButtonStyle.primary, emoji="➡️")
    async def continue_callback(self, interaction: discord.Interaction, button: Button):
        if self.next_page == 2:
            modal = RenjuModal2(self.user_id, self.channel_id, self.guild)
        elif self.next_page == 3:
            modal = RenjuModal3(self.user_id, self.channel_id, self.guild)
        
        await interaction.response.send_modal(modal)

class RenjuStartView(View):
    def __init__(self, user_id: int, channel_id: int, guild: discord.Guild):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.channel_id = channel_id
        self.guild = guild
    
    @discord.ui.button(label="Commencer le formulaire", style=discord.ButtonStyle.primary, emoji="📝")
    async def start_callback(self, interaction: discord.Interaction, button: Button):
        modal = RenjuModal1(self.user_id, self.channel_id, self.guild)
        await interaction.response.send_modal(modal)

@bot.command(name='rcrenju')
@commands.has_permissions(administrator=True)
async def rcrenju(ctx, channel: discord.TextChannel = None):
    """Envoyer le formulaire RENJU en un seul clic"""
    if channel is None:
        channel = ctx.channel
    
    embed = discord.Embed(
        title="📋 **Formulaire de candidature de la RENJU**",
        description="**Fait ta candidature pour rejoindre la RENJU**\n\nCliquez sur le bouton ci-dessous pour commencer le formulaire.",
        color=discord.Color.red()
    )
    
    view = RenjuStartView(ctx.author.id, channel.id, ctx.guild)
    await ctx.send(embed=embed, view=view)
    await ctx.send(f"✅ Formulaire RENJU envoyé ! Les réponses seront envoyées dans {channel.mention}")

# ============= SYSTÈME DE TICKETS =============

class TicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    
    @discord.ui.select(
        custom_id="ticket_select",
        placeholder="Sélectionnez une catégorie de ticket.",
        options=[
            discord.SelectOption(label="Questions Serveur", description="Si vous avez une question concernant le serveur.", emoji="🏰"),
            discord.SelectOption(label="Gestion Staff", description="Devenir staff, réclamer un rankup ou récupérer des rôles.", emoji="👥"),
            discord.SelectOption(label="Gestion Abus", description="En cas de conflit ou problème avec un staff/membre.", emoji="⚠️"),
            discord.SelectOption(label="Gestion Coins", description="En cas de problème du bot coins.", emoji="🪙"),
            discord.SelectOption(label="Autre", description="Pour toute autre demande.", emoji="📝"),
        ]
    )
    async def select_callback(self, interaction: discord.Interaction, select: discord.ui.Select):
        category = select.values[0]
        
        if str(interaction.user.id) in tickets:
            return await interaction.response.send_message("❌ Vous avez déjà un ticket ouvert !", ephemeral=True)
        
        guild = interaction.guild
        category_obj = discord.utils.get(guild.categories, name="TICKETS")
        if not category_obj:
            try:
                category_obj = await guild.create_category("TICKETS")
            except Exception:
                category_obj = None

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }

        ticket_channel = await guild.create_text_channel(
            name=f"ticket-{interaction.user.name}",
            overwrites=overwrites,
            category=category_obj
        )
        
        tickets[str(interaction.user.id)] = ticket_channel.id
        save_json(TICKETS_FILE, tickets)
        
        embed = discord.Embed(
            title=f"🎫 Ticket - {category}",
            description=f"Bienvenue {interaction.user.mention} !\n\nUn membre du staff va vous répondre sous peu.\n**Catégorie:** {category}",
            color=discord.Color.green()
        )
        embed.set_footer(text="Cliquez sur le bouton ci-dessous pour fermer le ticket.")
        
        close_button = discord.ui.Button(
            label="Fermer le ticket", 
            style=discord.ButtonStyle.danger, 
            emoji="🔒",
            custom_id=f"close_ticket_{interaction.user.id}"
        )
        
        async def close_callback(close_interaction: discord.Interaction):
            await close_interaction.response.send_message("🔒 Fermeture du ticket dans 5 secondes...", ephemeral=False)
            await asyncio.sleep(5)
            tickets.pop(str(interaction.user.id), None)
            save_json(TICKETS_FILE, tickets)
            try:
                await ticket_channel.delete()
            except Exception:
                pass
        
        close_button.callback = close_callback
        view = discord.ui.View(timeout=None)
        view.add_item(close_button)
        
        await ticket_channel.send(embed=embed, view=view)
        await interaction.response.send_message(f"✅ Ticket créé : {ticket_channel.mention}", ephemeral=True)

@bot.command(name='ticket')
@commands.has_permissions(administrator=True)
async def setup_ticket(ctx):
    """Configure le système de tickets"""
    embed = discord.Embed(
        title="🎫 Système de Tickets",
        description="`L'assistance est disponible 24h/24 et 7j/7.`\n\n• Cliquez sur le menu ci-dessous !\n────────────\n• Sélectionnez la catégorie adaptée à votre demande !",
        color=discord.Color.blue()
    )
    embed.set_footer(text=f"Ticket")
    
    view = TicketView()
    await ctx.send(embed=embed, view=view)

# ============= SYSTÈME DE RÔLES =============

def build_role_select_view(guild: discord.Guild, options):
    view = discord.ui.View(timeout=None)
    select_options = []
    for opt in options:
        emoji = opt.get("emoji")
        select_options.append(discord.SelectOption(
            label=opt["label"],
            value=str(opt["role_id"]),
            description=opt.get("description", "")[:100],
            emoji=emoji
        ))
    select = discord.ui.Select(placeholder="Fais un choix", min_values=1, max_values=1, options=select_options)

    async def select_callback(interaction: discord.Interaction, select_obj: discord.ui.Select):
        selected_value = select_obj.values[0]
        role = guild.get_role(int(selected_value))
        if not role:
            return await interaction.response.send_message("❌ Rôle introuvable.", ephemeral=True)
        if role in interaction.user.roles:
            await interaction.user.remove_roles(role)
            await interaction.response.send_message(f"✅ Rôle {role.mention} retiré !", ephemeral=True)
        else:
            await interaction.user.add_roles(role)
            await interaction.response.send_message(f"✅ Rôle {role.mention} ajouté !", ephemeral=True)

    select.callback = select_callback
    view.add_item(select)
    return view

@bot.command(name='roleselector')
@commands.has_permissions(administrator=True)
async def role_selector(ctx, *, category_name: str = None):
    """Crée un sélecteur de rôles"""
    if not category_name:
        return await ctx.send("❌ Usage: `!roleselector \"Nom de la catégorie\"`")
    
    embed = discord.Embed(
        title=f"🎭 {category_name}",
        description="Choisis, dans une des options du sélecteur ci-dessous, le rôle qui te correspond :",
        color=discord.Color.purple()
    )
    
    view = discord.ui.View(timeout=None)
    select = discord.ui.Select(
        placeholder="Fais un choix",
        options=[
            discord.SelectOption(label="Exemple", description="Ajoutez des rôles avec !addroleoption", emoji="❓", value="0")
        ]
    )
    
    async def demo_cb(interaction: discord.Interaction, select_obj: discord.ui.Select):
        return await interaction.response.send_message("Utilisez la commande `!addroleoption <message_id> @role emoji description` pour ajouter de vraies options.", ephemeral=True)
    
    select.callback = demo_cb
    view.add_item(select)
    
    message = await ctx.send(embed=embed, view=view)
    await ctx.send(f"✅ Sélecteur de rôles créé ! ID du message: {message.id}\nAjoutez des rôles avec `!addroleoption {message.id} @role emoji description`")

@bot.command(name='addroleoption')
@commands.has_permissions(administrator=True)
async def add_role_option(ctx, message_id: int, role: discord.Role, emoji: str = None, *, description: str = ""):
    """Ajoute une option à un sélecteur de rôles existant"""
    key = str(message_id)
    options = roleselectors.get(key, [])
    label = f"{role.name}"
    option = {"label": label, "role_id": role.id, "description": description, "emoji": emoji}
    options.append(option)
    roleselectors[key] = options
    save_json(ROLES_FILE, roleselectors)

    try:
        try:
            message = await ctx.channel.fetch_message(message_id)
        except discord.NotFound:
            message = None
            for ch in ctx.guild.text_channels:
                try:
                    message = await ch.fetch_message(message_id)
                    break
                except Exception:
                    continue
            if message is None:
                return await ctx.send("❌ Message introuvable sur le serveur.")
        
        view = build_role_select_view(ctx.guild, options)
        await message.edit(view=view)
        await ctx.send(f"✅ Option ajoutée pour le message {message_id} : {role.mention}")
    except Exception as e:
        await ctx.send(f"❌ Impossible de mettre à jour le message : {e}")

@bot.command(name='removeroleoption')
@commands.has_permissions(administrator=True)
async def remove_role_option(ctx, message_id: int, role: discord.Role):
    """Retire une option d'un sélecteur de rôles"""
    key = str(message_id)
    options = roleselectors.get(key, [])
    
    options = [opt for opt in options if opt["role_id"] != role.id]
    roleselectors[key] = options
    save_json(ROLES_FILE, roleselectors)

    try:
        try:
            message = await ctx.channel.fetch_message(message_id)
        except discord.NotFound:
            message = None
            for ch in ctx.guild.text_channels:
                try:
                    message = await ch.fetch_message(message_id)
                    break
                except Exception:
                    continue
            if message is None:
                return await ctx.send("❌ Message introuvable sur le serveur.")
        
        view = build_role_select_view(ctx.guild, options)
        await message.edit(view=view)
        await ctx.send(f"✅ Option supprimée pour le message {message_id} : {role.mention}")
    except Exception as e:
        await ctx.send(f"❌ Impossible de mettre à jour le message : {e}")

@bot.command(name='setuproles')
@commands.has_permissions(administrator=True)
async def setup_roles_example(ctx):
    """Exemple de configuration rapide pour les rôles genres"""
    embed = discord.Embed(
        title="🎭 Rôles Genres",
        description="Choisis, dans une des options du sélecteur ci-dessous, le rôle genre qui te correspond :",
        color=discord.Color.purple()
    )
    embed.set_footer(text=ctx.author.name, icon_url=ctx.author.avatar.url if ctx.author.avatar else None)
    
    # Créer ou récupérer les rôles
    homme_role = discord.utils.get(ctx.guild.roles, name="👔 : Homme")
    if not homme_role:
        homme_role = await ctx.guild.create_role(name="👔 : Homme", color=discord.Color.blue())
    
    femme_role = discord.utils.get(ctx.guild.roles, name="👗 : Femme")
    if not femme_role:
        femme_role = await ctx.guild.create_role(name="👗 : Femme", color=discord.Color.from_rgb(255, 192, 203))
    
    autres_role = discord.utils.get(ctx.guild.roles, name="🌿 : Autres")
    if not autres_role:
        autres_role = await ctx.guild.create_role(name="🌿 : Autres", color=discord.Color.green())
    
    options = [
        {"label": "👔 : Homme", "role_id": homme_role.id, "description": "Homme", "emoji": "👔"},
        {"label": "👗 : Femme", "role_id": femme_role.id, "description": "Femme", "emoji": "👗"},
        {"label": "🌿 : Autres", "role_id": autres_role.id, "description": "Autres", "emoji": "🌿"}
    ]
    view = build_role_select_view(ctx.guild, options)
    msg = await ctx.send(embed=embed, view=view)
    roleselectors[str(msg.id)] = options
    save_json(ROLES_FILE, roleselectors)

# ============= SYSTÈME DE NOTIFICATIONS =============

class NotificationView(discord.ui.View):
    def __init__(self, guild: discord.Guild, options):
        super().__init__(timeout=None)
        select_options = []
        for opt in options:
            emoji = opt.get("emoji")
            select_options.append(discord.SelectOption(
                label=opt["label"],
                value=str(opt["role_id"]),
                description=opt.get("description", "")[:100],
                emoji=emoji
            ))
        
        select = discord.ui.Select(placeholder="Choisir une notification", min_values=0, max_values=len(select_options), options=select_options)
        
        async def select_callback(interaction: discord.Interaction, select_obj: discord.ui.Select):
            user_roles = set(r.id for r in interaction.user.roles)
            desired_roles = set(int(v) for v in select_obj.values)
            
            for opt in options:
                role_id = opt["role_id"]
                role = guild.get_role(role_id)
                if not role:
                    continue
                
                if role_id in desired_roles and role_id not in user_roles:
                    await interaction.user.add_roles(role)
                elif role_id not in desired_roles and role_id in user_roles:
                    await interaction.user.remove_roles(role)
            
            await interaction.response.send_message("✅ Vos préférences de notifications ont été mises à jour !", ephemeral=True)
        
        select.callback = select_callback
        self.add_item(select)

@bot.command(name='setupnotifications')
@commands.has_permissions(administrator=True)
async def setup_notifications(ctx, *, title: str = "Notifications"):
    """Configure un système de notifications"""
    embed = discord.Embed(
        title=f"🔔 {title}",
        description="Sélectionnez les notifications que vous souhaitez recevoir :",
        color=discord.Color.orange()
    )
    embed.set_footer(text=ctx.author.name, icon_url=ctx.author.avatar.url if ctx.author.avatar else None)
    
    view = discord.ui.View(timeout=None)
    select = discord.ui.Select(
        placeholder="Aucune notification configurée",
        options=[
            discord.SelectOption(label="Exemple", description="Ajoutez des notifications avec !addnotification", emoji="❓", value="0")
        ]
    )
    
    async def demo_cb(interaction: discord.Interaction, select_obj: discord.ui.Select):
        return await interaction.response.send_message("Utilisez `!addnotification <message_id> @role emoji description` pour ajouter des notifications.", ephemeral=True)
    
    select.callback = demo_cb
    view.add_item(select)
    
    message = await ctx.send(embed=embed, view=view)
    await ctx.send(f"✅ Système de notifications créé ! ID du message: {message.id}")

@bot.command(name='addnotification')
@commands.has_permissions(administrator=True)
async def add_notification(ctx, message_id: int, role: discord.Role, emoji: str = None, *, description: str = ""):
    """Ajoute une notification"""
    key = str(message_id)
    options = notifications.get(key, [])
    option = {"label": role.name, "role_id": role.id, "description": description, "emoji": emoji}
    options.append(option)
    notifications[key] = options
    save_json(NOTIFICATIONS_FILE, notifications)

    try:
        try:
            message = await ctx.channel.fetch_message(message_id)
        except discord.NotFound:
            message = None
            for ch in ctx.guild.text_channels:
                try:
                    message = await ch.fetch_message(message_id)
                    break
                except Exception:
                    continue
            if message is None:
                return await ctx.send("❌ Message introuvable.")
        
        view = NotificationView(ctx.guild, options)
        await message.edit(view=view)
        await ctx.send(f"✅ Notification ajoutée : {role.mention}")
    except Exception as e:
        await ctx.send(f"❌ Erreur: {e}")

@bot.command(name='removenotification')
@commands.has_permissions(administrator=True)
async def remove_notification(ctx, message_id: int, role: discord.Role):
    """Retire une notification"""
    key = str(message_id)
    options = notifications.get(key, [])
    
    options = [opt for opt in options if opt["role_id"] != role.id]
    notifications[key] = options
    save_json(NOTIFICATIONS_FILE, notifications)

    try:
        try:
            message = await ctx.channel.fetch_message(message_id)
        except discord.NotFound:
            message = None
            for ch in ctx.guild.text_channels:
                try:
                    message = await ch.fetch_message(message_id)
                    break
                except Exception:
                    continue
            if message is None:
                return await ctx.send("❌ Message introuvable.")
        
        view = NotificationView(ctx.guild, options)
        await message.edit(view=view)
        await ctx.send(f"✅ Notification supprimée : {role.mention}")
    except Exception as e:
        await ctx.send(f"❌ Erreur: {e}")

# ============= COMMANDES UTILITAIRES =============

@bot.event
async def on_ready():
    print(f'Bot connecté en tant que {bot.user}')
    
    # Recharger les views des formulaires
    for form_name, form_config in forms_data.items():
        view = FormButton(form_config, form_config['channel_id'])
        bot.add_view(view)
    
    await bot.change_presence(activity=discord.Game(name="Renju RC V.11 | Formulaire RC by Slender____"))
    print("✅ Tous les systèmes chargés !")

@bot.command(name='help')
async def help_command(ctx):
    """Affiche la liste des commandes disponibles"""
    embed = discord.Embed(
        title="📜 Commandes Disponibles",
        description="Voici les commandes que vous pouvez utiliser avec ce bot :",
        color=discord.Color.blue()
    )
    
    embed.add_field(name="🎟️ **TICKETS**", value="", inline=False)
    embed.add_field(name="!ticket", value="Configure le système de tickets.", inline=False)
    
    embed.add_field(name="📝 **FORMULAIRES**", value="", inline=False)
    embed.add_field(name="!form create <nom> <#canal>", value="Créer un formulaire interactif", inline=False)
    embed.add_field(name="!form createjson <nom> <#canal> <json>", value="Créer avec JSON (50 champs max)", inline=False)
    embed.add_field(name="!form send <nom>", value="Envoyer un formulaire créé", inline=False)
    embed.add_field(name="!form list", value="Lister tous les formulaires", inline=False)
    embed.add_field(name="!form delete <nom>", value="Supprimer un formulaire", inline=False)
    embed.add_field(name="!form template", value="Afficher un template JSON", inline=False)
    
    embed.add_field(name="🎭 **RÔLES**", value="", inline=False)
    embed.add_field(name="!roleselector \"nom\"", value="Crée un sélecteur de rôles vide", inline=False)
    embed.add_field(name="!addroleoption <msg_id> @role emoji description", value="Ajoute un rôle au sélecteur", inline=False)
    embed.add_field(name="!removeroleoption <msg_id> @role", value="Retire un rôle du sélecteur", inline=False)
    embed.add_field(name="!setuproles", value="Crée un exemple de sélecteur genres", inline=False)
    
    embed.add_field(name="🔔 **NOTIFICATIONS**", value="", inline=False)
    embed.add_field(name="!setupnotifications \"titre\"", value="Crée un sélecteur de notifications", inline=False)
    embed.add_field(name="!addnotification <msg_id> @role emoji description", value="Ajoute une notification", inline=False)
    embed.add_field(name="!removenotification <msg_id> @role", value="Retire une notification", inline=False)
    
    embed.add_field(name="⚙️ **UTILITAIRE**", value="", inline=False)
    embed.add_field(name="!nuke", value="Recréé le canal à la même position", inline=False)
    embed.add_field(name="!ping", value="Affiche la latence du bot", inline=False)
    
    await ctx.send(embed=embed)

@bot.command(name='ping')
async def ping(ctx):
    """Affiche la latence du bot"""
    latency = round(bot.latency * 1000)
    embed = discord.Embed(
        title="🏓 Pong!",
        description=f"Latence: **{latency}ms**",
        color=discord.Color.green()
    )
    await ctx.send(embed=embed)

@bot.command(name='nuke')
@commands.has_permissions(administrator=True)
async def nuke_channel(ctx):
    """Supprime et recrée le canal actuel à la même position"""
    channel = ctx.channel
    position = channel.position
    new_channel = await channel.clone()
    await new_channel.edit(position=position)
    await channel.delete()
    msg = await new_channel.send("💥 Ce canal a été recréé !")
    await asyncio.sleep(10)
    await msg.delete()

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ Vous n'avez pas les permissions nécessaires.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"❌ Argument manquant. Utilisez `!help` pour plus d'informations.")
    elif isinstance(error, commands.CommandNotFound):
        pass

if __name__ == "__main__":
    TOKEN = os.getenv("DISCORD_TOKEN")
    
    if not TOKEN:
        token_file = os.path.join(DATA_DIR, "token.txt")
        if os.path.isfile(token_file):
            with open(token_file, "r", encoding="utf-8") as f:
                TOKEN = f.read().strip()

    if not TOKEN:
        print("Erreur: token introuvable. Définissez DISCORD_TOKEN ou créez token.txt")
        sys.exit(1)

    try:
        print("Démarrage du bot...")
        bot.run(TOKEN)
    except discord.LoginFailure:
        print("ERREUR: Token invalide.")
        sys.exit(1)
    except Exception as e:
        print(f"Erreur: {e}")
        sys.exit(1)
