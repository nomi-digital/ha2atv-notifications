"""The few words the integration itself puts on the television, and in the preview."""

WORDS: dict[str, dict[str, str]] = {
    "en": {
        "quiet_hours": "Quiet hours",
        "held": "{count} notifications",
        "peak": "Peak {value}",
        "decimal": ".",
        "more": "Press {button} for more",
        "new": "New notification",
        "first_title": "HA2ATV",
        "first": "Notifications will show here",
        "test_title": "Test notification",
        "test": "Notifications are working",
        "laundry": "Laundry",
        "washing": "The washer is done",
        "battery": "Sensor battery low",
        "dryer": "Dryer finished",
        "bins": "Take out the trash",
        "batteries_title": "Low batteries",
        "batteries": "4 devices need new batteries",
        "batteries_list": (
            "Hallway motion sensor: 8%\n"
            "Bathroom humidity sensor: 12%\n"
            "Living room remote: 15%\n"
            "Laundry water sensor: 19%"
        ),
    },
    "de": {
        "quiet_hours": "Ruhezeiten",
        "held": "{count} Benachrichtigungen",
        "peak": "Max. {value}",
        "decimal": ",",
        "more": "Für mehr {button} drücken",
        "new": "Neue Benachrichtigung",
        "first_title": "HA2ATV",
        "first": "Hier erscheinen Benachrichtigungen",
        "test_title": "Test",
        "test": "Benachrichtigungen funktionieren",
        "laundry": "Wäsche",
        "washing": "Die Wäsche ist fertig",
        "battery": "Batterie schwach",
        "dryer": "Trockner ist fertig",
        "bins": "Heute Müll rausstellen",
        "batteries_title": "Batterien schwach",
        "batteries": "4 Geräte brauchen neue Batterien",
        "batteries_list": (
            "Bewegungsmelder Flur: 8 %\n"
            "Feuchtesensor Bad: 12 %\n"
            "Fernbedienung Wohnzimmer: 15 %\n"
            "Wassersensor Waschküche: 19 %"
        ),
    },
    "es": {
        "quiet_hours": "Horas de silencio",
        "held": "{count} notificaciones",
        "peak": "Máx. {value}",
        "decimal": ",",
        "more": "Pulsa {button} para ver más",
        "new": "Nueva notificación",
        "first_title": "HA2ATV",
        "first": "Las notificaciones aparecerán aquí",
        "test_title": "Prueba",
        "test": "Las notificaciones funcionan",
        "laundry": "Colada",
        "washing": "La lavadora ha terminado",
        "battery": "Batería baja",
        "dryer": "La secadora ha terminado",
        "bins": "Hoy toca sacar la basura",
        "batteries_title": "Batería baja",
        "batteries": "4 dispositivos necesitan pilas nuevas",
        "batteries_list": (
            "Sensor de movimiento del pasillo: 8 %\n"
            "Sensor de humedad del baño: 12 %\n"
            "Mando del salón: 15 %\n"
            "Sensor de agua del lavadero: 19 %"
        ),
    },
    "fr": {
        "quiet_hours": "Heures calmes",
        "held": "{count} notifications",
        "peak": "Max. {value}",
        "decimal": ",",
        "more": "Plus d’infos : appuyez sur {button}",
        "new": "Nouvelle notification",
        "first_title": "HA2ATV",
        "first": "Les notifications s’afficheront ici",
        "test_title": "Notification de test",
        "test": "Les notifications fonctionnent",
        "laundry": "Lessive",
        "washing": "La lessive est terminée",
        "battery": "Pile faible",
        "dryer": "Sèche-linge terminé",
        "bins": "Sortir les poubelles",
        "batteries_title": "Piles faibles",
        "batteries": "4 appareils ont besoin de piles neuves",
        "batteries_list": (
            "Détecteur de mouvement du couloir : 8 %\n"
            "Capteur d’humidité de la salle de bains : 12 %\n"
            "Télécommande du salon : 15 %\n"
            "Capteur d’eau de la buanderie : 19 %"
        ),
    },
    "nl": {
        "quiet_hours": "Stille uren",
        "held": "{count} meldingen",
        "peak": "Max. {value}",
        "decimal": ",",
        "more": "Druk op {button} voor meer",
        "new": "Nieuwe melding",
        "first_title": "HA2ATV",
        "first": "Meldingen verschijnen hier",
        "test_title": "Testmelding",
        "test": "Meldingen werken",
        "laundry": "Was",
        "washing": "De was is klaar",
        "battery": "Batterij bijna leeg",
        "dryer": "Droger is klaar",
        "bins": "Container buitenzetten",
        "batteries_title": "Batterijen bijna leeg",
        "batteries": "4 apparaten hebben nieuwe batterijen nodig",
        "batteries_list": (
            "Bewegingssensor gang: 8%\n"
            "Vochtsensor badkamer: 12%\n"
            "Afstandsbediening woonkamer: 15%\n"
            "Watersensor wasruimte: 19%"
        ),
    },
}

# What the note above "Someone is at the door" says until the owner writes their own.
# English for now, whatever the language.
DOOR_NOTE = "This is a message from Home Assistant. Please disregard the text below"


def words(language: str) -> dict[str, str]:
    """Return the words for Home Assistant's language, or English."""
    return WORDS.get(language.split("-")[0], WORDS["en"])
