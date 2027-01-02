# HA2ATV Notifications guide

Every setting, field and limit. To install, start with the [setup steps](../README.md#set-up).

- [Ready-made automations](#ready-made-automations)
- [Notifications from automations](#notifications-from-automations)
- [Pictures and emoji](#pictures-and-emoji)
- [Live updates](#live-updates)
- [Choose the Apple TV](#choose-the-apple-tv)
- [Home Assistant notifications](#home-assistant-notifications)
- [Categories](#categories)
- [Quiet hours](#quiet-hours)
- [Settings](#settings)
- [Mute HA2ATV Virtual Doorbell on other devices](#mute-ha2atv-virtual-doorbell-on-other-devices)
- [Limits](#limits)
- [What it adds to your system](#what-it-adds-to-your-system)
- [Other ways to install](#other-ways-to-install)
- [Troubleshooting](#troubleshooting)
- [Update](#update)
- [Remove](#remove)

## Ready-made automations

Seven automations to set up without YAML.

1. Go to **Settings > Devices & services > HA2ATV Notifications** and select **HA2ATV Notifications settings**.
2. Under **Ready-made automations**, select **Set up** beside the one you want.
3. Choose your sensors, then select **Save**.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ready-made-dark.png">
  <img src="images/ready-made-light.png" width="420" alt="Ready-made automations on the settings page, each with a Set up button: Appliance finished, Low batteries, Car charged, Left open, Camera picture, Now playing and Reminder">
</picture>

| Automation | Needs | On Apple TV |
| --- | --- | --- |
| Appliance finished | A power sensor, such as a smart plug | Opens to a graph with the running time. Add an energy sensor and a price for energy and cost. |
| Low batteries | Battery sensors, found automatically | One list a day, lowest first, with live levels. No notification when all are above your level. |
| Car charged | A charging sensor and a battery sensor | Opens to the charge level and charging time. Add sensors for range, energy and cost. Battery and range update live. |
| Left open | Door, window or garage sensors | Urgent, after the minutes you choose. Repeats every minute for up to 30 minutes, until closed. Opens to live minutes. |
| Camera picture | A camera and its motion or person sensor | Opens to the picture |
| Now playing | A music player, such as Spotify, Sonos or Music Assistant | The song, artist and album art. Opens to live progress. New in version 1.5. |
| Reminder | Nothing | Your message, on the days and at the time you choose |

- **Now playing:** choose **Every song** or **Only when music starts**. Movies, shows and skipped songs are left out. Speakers playing together show one notification. Songs leave no copy in Home Assistant, and do not show during quiet hours.
- **More than one:** set up the same automation again for a dryer or a second car.
- **One Apple TV:** choose it under **Apple TV**. Every Apple TV shows the notification if left empty.
- **Only while you're watching:** choose your TV or amplifier under **Only while this is on**.
- **Appliance finished too early or too late:** raise **For** if the appliance pauses during a cycle. Set **Power below** above the power it uses on standby.
- **Change or remove:** find it with your other automations under **Settings > Automations & scenes**.

<img src="images/details-playing.webp" width="720" alt="A song notification with its album art over a paused movie. It opens full screen to show the album art, song, artist, album and room, with a progress bar that moves as the song plays">

To share one or read its YAML, see the [blueprints folder](../blueprints).

## Notifications from automations

An automation can send a notification with its own title, icon and color. To make your first automation, see Home Assistant's [automation tutorial](https://www.home-assistant.io/getting-started/automation/). In the [automation editor](https://www.home-assistant.io/docs/automation/editor/), select **Add action** under **Then do** and choose **Show a notification on Apple TV**.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/automation-action-dark.jpg">
  <img src="images/automation-action-light.jpg" width="300" alt="The Show a notification on Apple TV action in Home Assistant's automation editor, with fields for the message, title, details, camera, picture, graph, icon, category, Apple TV and icon color, and switches for Urgent and Repeat until dismissed">
</picture>

A bedtime reminder in YAML, for an automation that starts at a set time:

```yaml
action: ha2atv_notifications.send
data:
  title: Bedtime
  message: >-
    15 minutes to go.
    Have you brushed your teeth?
  icon: mdi:toothbrush
  color: purple
```

| Field | Required | Use |
| --- | --- | --- |
| `message` | Yes | The notification's text. Long messages make the notification taller. |
| `title` | No | Short heading beside the icon. An emoji at the start becomes the icon. |
| `icon` | No | A Material Design icon, such as `mdi:toothbrush`. The HA2ATV icon appears if left empty. |
| `color` | No | `blue`, `green`, `orange`, `red`, `purple` or `gray`. The icon color in the settings applies if left empty. |
| `details` | No | Values, a list or longer text to read when the notification is opened. See [Details](#details). |
| `camera` | No | A camera or image entity. Its picture is taken when the notification is sent. See [Details](#details). |
| `picture` | No | A person, media player or image entity. Its picture replaces the icon. See [Pictures and emoji](#pictures-and-emoji). |
| `graph` | No | A sensor with a number. Its history appears when the notification is opened. See [Graphs](#graphs). |
| `graph_length` | No | How far back the graph goes, such as `"01:30:00"`. From 1 minute to 24 hours, and 24 hours if left empty. |
| `urgent` | No | `true` gives the notification a red icon and shows it before others that are waiting. The one on screen stays until it leaves. Do not rely on it for smoke, carbon monoxide, security or medical alarms. |
| `repeat` | No | `true` shows the notification again every minute for up to 30 minutes, until someone opens or closes it on an Apple TV. Always urgent. See [Repeat until dismissed](#repeat-until-dismissed). |
| `apple_tv` | No | The name of one Apple TV, or a list of names. Every Apple TV shows the notification if left empty. See [Choose the Apple TV](#choose-the-apple-tv). |
| `category` | No | Replaces the automation's [category](#categories) for this notification. |

An automation that also [creates a persistent notification](https://www.home-assistant.io/actions/persistent_notification.create/) shows twice: once from this action and once from Notifications. Use one or the other.

The standard [`notify.send_message`](https://www.home-assistant.io/actions/notify.send_message/) action works too, with the HA2ATV Virtual Doorbell notify entity as its target. It takes a message and a title.

### Details

Add values, longer text or a camera picture to a notification. The notification stays short. Press the TV button on the remote to open the details full screen, and Back to return to what you were watching.

<img src="images/details-car.webp" width="720" alt="A Car charged notification over a paused movie. It opens full screen to show the battery at 80% in a ring, beside range, energy added, cost, charging time and finish time">

```yaml
alias: Car charged
triggers:
  - trigger: state
    entity_id: binary_sensor.car_charging
    from: "on"
    to: "off"
variables:
  minutes: >-
    {{ ((now() - trigger.from_state.last_changed)
       .total_seconds() / 60) | int }}
actions:
  - action: ha2atv_notifications.send
    data:
      title: Car charged
      message: Ready for the morning
      icon: mdi:ev-station
      color: green
      details: |-
        {% macro get(name) %}{{ states(
          'sensor.' ~ name,
          with_unit=True) }}{% endmacro %}
        Battery: {{ get('car_battery') }}
        Range: {{ get('car_range') }}
        Energy added: {{ get('car_energy') }}
        Cost: ${{ '%.2f' | format(
          states('sensor.car_energy')
          | float(0) * 0.12) }}
        Charging time: {{ minutes // 60 }} h {{ minutes % 60 }} min
        Finished at: {{ now().strftime('%-I:%M %p') }}
```

#### Format

In the automation editor, type the lines in the **Details** field.

- Start with `details: |-` in YAML. It keeps each line separate.
- Write one value per line as `Name: value`, with a space after the colon. Use at least two lines.
- Put a space between a number and its unit, such as `248 mi`. Units of up to eight characters appear smaller than the number.
- Write percentages from 0 to 100 with a percent sign, such as `80%`, for a ring or bars.
- Keep each value to 24 characters, not counting its name. If one value is longer, or a line is not a `Name: value`, all lines appear as text.

#### Layouts

The values decide the layout:

| Details | Layout |
| --- | --- |
| One percentage and one to six other values | Ring, with the other values beside it. Tiles if the names are too long to fit. |
| Percentages only, two or more | Bars, up to about eight |
| Three values of any other mix | First value larger, with the other two beside it |
| Two, four, five or six values of any other mix | Tiles |
| More values, or long names | List, in two columns if needed |
| Sentences | Text, as large as fits |

**Bars**

<img src="images/details-batteries.webp" width="720" alt="A Batteries notification over a paused movie. It opens full screen to show the battery levels of four devices as bars">

Automation: [Low batteries](#low-batteries)

**Tiles**

<img src="images/details-laundry.webp" width="720" alt="A Laundry notification over a paused movie. It opens full screen to show the program, time, water, energy, temperature and spin speed as tiles">

```yaml
alias: Laundry
triggers:
  - trigger: state
    entity_id: binary_sensor.washer_running
    from: "on"
    to: "off"
variables:
  minutes: >-
    {{ ((now() - trigger.from_state.last_changed)
       .total_seconds() / 60) | int }}
actions:
  - action: ha2atv_notifications.send
    data:
      title: Laundry
      message: The wash is done
      icon: mdi:washing-machine
      color: blue
      details: |-
        {% macro get(name) %}{{ states(
          'sensor.' ~ name,
          with_unit=True) }}{% endmacro %}
        Program: {{ state_translated(
          'sensor.washer_program') }}
        Time: {{ minutes // 60 }} h {{ minutes % 60 }} min
        Water: {{ get('washer_water') }}
        Energy: {{ get('washer_energy') }}
        Temperature: {{ get('washer_temperature') }}
        Spin: {{ get('washer_spin') }}
```

**Three values**

<img src="images/details-three.webp" width="720" alt="An Electricity notification opened full screen on Apple TV: the cost in large numbers, beside the energy from the grid and from solar">

```yaml
alias: Electricity
triggers:
  - trigger: time
    at: "21:00:00"
actions:
  - action: ha2atv_notifications.send
    data:
      title: Electricity
      message: Used today
      icon: mdi:home-lightning-bolt
      color: orange
      details: |-
        {% macro get(name) %}{{ states(
          'sensor.' ~ name,
          with_unit=True) }}{% endmacro %}
        Cost: ${{ '%.2f' | format(
          states('sensor.grid_today')
          | float(0) * 0.18) }}
        From the grid: {{ get('grid_today') }}
        From solar: {{ get('solar_today') }}
```

**Ring with up to three values**

<img src="images/details-solar.webp" width="720" alt="A Solar notification over a paused movie. It opens full screen to show self-use at 72% in a ring, beside the energy produced, the energy exported and the amount earned">

```yaml
alias: Solar
triggers:
  - trigger: sun
    event: sunset
variables:
  produced: >-
    {{ states('sensor.solar_today') | float(0) }}
  exported: >-
    {{ states('sensor.export_today') | float(0) }}
conditions:
  - condition: template
    value_template: "{{ produced > 0 }}"
actions:
  - action: ha2atv_notifications.send
    data:
      title: Solar
      message: Today's energy
      icon: mdi:solar-power
      color: orange
      details: |-
        {% macro get(name) %}{{ states(
          'sensor.' ~ name,
          with_unit=True) }}{% endmacro %}
        Self-use: {{ (100 - 100 * exported
          / produced) | round }}%
        Produced: {{ get('solar_today') }}
        Exported: {{ get('export_today') }}
        Earned: ${{ '%.2f' | format(
          exported * 0.205) }}
```

#### Graphs

Choose a sensor under **Graph**, or use `graph` in YAML. The line covers the time before the notification, with up to five values from `details` beside it.

<img src="images/details-graph.webp" width="720" alt="A Washer finished notification opened full screen on Apple TV: a graph of the power used, beside the time, energy and cost">

For a washer, dryer or dishwasher, set up [Appliance finished](#ready-made-automations). This automation shows the last six hours of a freezer that is warming up:

<img src="images/details-freezer.webp" width="720" alt="A Freezer notification opened full screen on Apple TV: a graph of its temperature over six hours, rising above the limit">

```yaml
alias: Freezer temperature
triggers:
  - trigger: numeric_state
    entity_id: sensor.freezer_temperature
    above: 10
    for: "00:15:00"
actions:
  - action: ha2atv_notifications.send
    data:
      title: Freezer
      message: >-
        Now {{ states('sensor.freezer_temperature',
        with_unit=True) }}
      icon: mdi:fridge-alert
      color: red
      graph: sensor.freezer_temperature
      graph_length: "06:00:00"
```

Replace `sensor.freezer_temperature` with your own sensor, and `10` with your limit in the sensor's unit.

- **History:** comes from Home Assistant's [recorder](https://www.home-assistant.io/integrations/recorder/). A sensor left out of the recorder has no history to show.
- **More than five values:** the notification shows its values without the graph.

#### Values from your sensors

The examples above are complete automations. In Home Assistant, go to **Settings > Automations & scenes** and create an automation. Open the three-dot menu, select **Edit in YAML** and paste one. Then replace the entity names, such as `car_battery`, with your own.

- **Sensor value with its unit:** `{{ get('car_range') }}`, using the short macro at the top of `details`. On its own: `{{ states('sensor.car_range', with_unit=True) }}`
- **Charging and washing time:** counted from when the charger or washer turned on.
- **Cost and earnings:** energy multiplied by your price per kWh. Change `0.12`, `0.18` and `0.205`.
- **Self-use:** worked out from the solar energy produced and exported today.

Remove any line you have no sensor for. More in the [Home Assistant guide to templates](https://www.home-assistant.io/docs/configuration/templating/).

#### Low batteries

To set this up without YAML, use **Low batteries** in [ready-made automations](#ready-made-automations). To write your own, start with this one. It checks every day at 6 PM and lists each battery below 20%, lowest first. Nothing is sent when all batteries are above that level.

In Home Assistant, go to **Settings > Automations & scenes** and create an automation. Open the three-dot menu, select **Edit in YAML** and paste:

```yaml
alias: Low batteries
triggers:
  - trigger: time
    at: "18:00:00"
variables:
  low: >-
    {% set ns = namespace(rows=[]) %}
    {% for s in states.sensor
       if s.attributes.device_class == 'battery'
       and s.state | is_number
       and s.state | float < 20 %}
      {% set ns.rows = ns.rows + [[s.state | int,
         s.name | replace(' Battery', '')]] %}
    {% endfor %}
    {{ ns.rows | sort }}
conditions:
  - condition: template
    value_template: "{{ low | count > 0 }}"
actions:
  - action: ha2atv_notifications.send
    data:
      title: Batteries
      message: "{{ low | count }} running low"
      icon: mdi:battery-alert
      color: orange
      details: |-
        {% for level, name in low %}
        {{ name }}: {{ level }}%
        {% endfor %}
```

- **Time and level:** change `18:00:00` and `20`.
- **Names:** " Battery" is removed from each sensor name. If Home Assistant is in another language, use its word instead.
- **Batteries included:** every sensor that reports a battery percentage. Devices that report only low or normal are not listed.

#### More about details

- **Colors:** rings and bars use the icon color. Battery levels are red below 10%, orange below 20% and green from there. To get these colors, use the word "battery" in the names or choose a battery icon.
- **Camera picture:** choose a camera under **Camera**, or use `camera: camera.driveway` in YAML. A camera has 5 seconds to answer. After that, the notification appears without its picture.
- **Without details:** any notification can be opened. Its message fills the screen in large text.

To show details in the notification itself, or to turn them off, use **Details** in the [settings](#settings).

### Pictures and emoji

New in version 1.5.

#### Pictures

Choose a person, media player or image under **Picture**, or use `picture` in YAML. Album art and images show large, beside the message. This automation shows who arrived home:

```yaml
alias: Arrived home
triggers:
  - trigger: state
    entity_id:
      - person.sam
      - person.alex
    to: home
actions:
  - action: ha2atv_notifications.send
    data:
      title: "{{ trigger.to_state.name }}"
      message: Arrived home
      picture: "{{ trigger.entity_id }}"
```

- **People:** add photos in Home Assistant under **Settings > People**.
- **No picture available:** the notification appears with its icon.

#### Emoji

Start the title with an emoji, or the message if there is no title:

<img src="images/emoji.png" width="720" alt="Three notifications with emoji as their icons: a cake for Sam's birthday, a wastebasket for trash collection and a seedling for the kitchen garden">

```yaml
alias: Water the herbs
triggers:
  - trigger: numeric_state
    entity_id: sensor.herb_moisture
    below: 20
actions:
  - action: ha2atv_notifications.send
    data:
      title: 🌱 Herbs
      message: >-
        Time to water. Soil moisture is
        {{ states('sensor.herb_moisture', with_unit=True) }}.
```

Leave `icon` empty. A notification with an icon keeps it. Other emoji in the text are left out.

### Live updates

Open a notification full screen and it keeps up with Home Assistant. New in version 1.5.

| Notification | Live in full screen |
| --- | --- |
| Now playing | Song, album art and progress |
| Any notification with `graph` | The graph |
| Car charged | Battery and range |
| Low batteries | Battery levels |
| Left open | Minutes open, then **Closed** |

<img src="images/details-open.webp" width="720" alt="A Garage door notification over a paused movie. It opens full screen, where the minutes open count up, then it turns green and shows Closed">

- **Set up in version 1.4:** select **Update** to make Car charged, Low batteries and Left open live. See [Update](#update).
- **In the corner:** the notification itself stays as it was when sent.

### Repeat until dismissed

Turn on **Repeat until dismissed** for a message that needs a response, such as an open freezer. To dismiss the notification on every Apple TV, open it full screen or press Back on the remote while it is on screen.

To stop it from an automation, such as when the freezer door closes, use the action **Stop repeating a notification** with the same title:

```yaml
action: ha2atv_notifications.stop_repeating
data:
  title: Freezer
```

Every repeating notification stops if `title` is left empty.

### Choose the Apple TV

For homes with more than one Apple TV. Each one you add gets its own Virtual Doorbell, so an automation can send a notification to that TV only.

1. In Home Assistant, go to **Settings > Devices & services > HA2ATV Notifications** and select **Add an Apple TV**. Enter a name, such as Bedroom.
2. Open **Notifications** and scan the new QR code with your iPhone or iPad, as you did during setup.
3. On each of your other Apple TVs, go to **Settings > AirPlay and Apple Home > Cameras & Doorbells** and turn off **Doorbell Notifications** for **HA2ATV Bedroom**. Keep **HA2ATV Virtual Doorbell** on, because it reaches every Apple TV.
4. In your automation, choose the TV under **Apple TV**. In YAML, use its name:

```yaml
action: ha2atv_notifications.send
data:
  title: Bedtime
  message: 15 minutes to go
  apple_tv: Bedroom
```

### Send only while the TV is playing

This automation needs a media player for your TV in Home Assistant, such as the one from the [Apple TV integration](https://www.home-assistant.io/integrations/apple_tv/). Replace both entity names with your own.

```yaml
alias: Washer done on Apple TV
triggers:
  - trigger: state
    entity_id: binary_sensor.washer
    from: "on"
    to: "off"
conditions:
  - condition: state
    entity_id: media_player.living_room
    state: playing
actions:
  - action: ha2atv_notifications.send
    data:
      title: Laundry
      message: The washer is done
      icon: mdi:washing-machine
```

## Home Assistant notifications

Everything in Home Assistant's **Notifications** appears on Apple TV: [persistent notifications](https://www.home-assistant.io/integrations/persistent_notification/) from Home Assistant, from other integrations and from your automations. **Show Home Assistant notifications** in the [settings](#settings) turns all of this off.

- Messages appear as plain text, sized to read across the room.
- A notification from an automation uses that automation's [category](#categories).
- A notification that keeps updating, such as a download showing its progress, appears three times in ten minutes at most.
- A failed sign-in shows once every 10 minutes at most. To keep them off the TV, turn off **Show failed sign-ins**.

## Categories

Choose which kinds of notification reach the TV, using the [categories](https://www.home-assistant.io/docs/organizing/categories/) you give your automations in Home Assistant. To set one, go to **Settings > Automations & scenes**, open the menu beside an automation and choose **Assign category**.

Each category has a switch in the [settings](#settings) after its first notification.

- Notifications without a category always show.
- Category names ignore capital letters.
- Notifications in a switched-off category still leave a copy in Notifications while **Keep a copy in Home Assistant** is on.
- A switched-on category leaves the list after 90 days without a notification and returns with its next notification. A switched-off category stays.

## Quiet hours

Hold notifications overnight and read them together in the morning.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/quiet-hours-dark.png">
  <img src="images/quiet-hours-light.png" width="420" alt="Quiet hours on the settings page: Hold notifications turned on, from 10 PM until 7 AM, then Show as a list">
</picture>

1. In the [settings](#settings), turn on **Hold notifications** under **Quiet hours**.
2. Choose the times under **From** and **Until**.
3. Under **When quiet hours end**, choose **Show as a list** or **Don't show**.

<img src="images/quiet-hours-list.webp" width="720" alt="Five notifications from the night in one list, opened full screen on Apple TV: dryer, dishwasher, car, batteries and trash">

- **Urgent notifications** still show, and so do those that repeat until dismissed.
- **In the morning:** a few held notifications appear together. If there are too many to fit, the notification shows how many. Press the TV button on the remote to open the list, with up to ten on screen.
- **Apple TV off at that time:** the list may not appear. Copies are in Home Assistant's Notifications while **Keep a copy in Home Assistant** is on.
- **Up to 50** are held for each Virtual Doorbell, and kept if Home Assistant restarts.
- **Camera pictures** are not held. Those notifications appear with their text only.

## Settings

Go to **Settings > Devices & services > HA2ATV Notifications** and select **HA2ATV Notifications settings**. The preview follows each choice, and the next notification uses it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/settings-dark.jpg">
  <img src="images/settings-light.jpg" alt="The settings page: a notification previewed on a television, with ready-made automations, appearance, notification and quiet hours settings">
</picture>

| Setting | Choices |
| --- | --- |
| Text size | Standard, Large or Extra large. Long messages use smaller text and a taller notification. |
| Icon size | Standard, Small or No icon |
| Icon color | Blue, green, orange, red, purple or gray, for notifications without a color of their own |
| Background | Dark, Black or Light |
| Time | Automatic, 12-hour, 24-hour or Off. Automatic follows the country set in Home Assistant. |
| Explain the door message | On or off. On for new installs from version 1.2. Adds a note above "Someone is at the door", in your own words if you like. A long message uses that room instead. |
| Details | When opened, In the notification or Off. Applies to lists, longer messages and camera pictures. |
| Show Home Assistant notifications | On or off |
| Show failed sign-ins | On or off. Home Assistant's warnings about wrong sign-ins and blocked addresses, each shown once every 10 minutes at most. |
| Keep a copy in Home Assistant | On or off. Copies of notifications from automations stay in Notifications until dismissed, and appear in HA2ATV. The newest 100 are kept. |
| Hold notifications | On or off, with a start and end time. See [Quiet hours](#quiet-hours). |
| When quiet hours end | Show as a list or Don't show |
| Categories | A switch for each category your notifications have used |

**Pair with Apple Home** is at the top of the page until HA2ATV Virtual Doorbell is in your Apple Home. After pairing, **Connection** at the bottom lists the ports it uses. See [separate networks and VLANs](#separate-networks-and-vlans).

## Mute HA2ATV Virtual Doorbell on other devices

Optional. Stop HA2ATV Virtual Doorbell notifications on your other devices, and keep them on Apple TV. Set separately on each device.

In the Home app, tap the More button, then **Home Settings > Cameras & Doorbells > HA2ATV Virtual Doorbell**, and turn off notifications. Other doorbells keep their own settings. Repeat for each Apple TV you added.

To hide HA2ATV Virtual Doorbell in the Home app, touch and hold it, then tap **Remove from Home View**. Notifications still appear on Apple TV, and on your iPhone until you mute them. Do not remove the accessory. Apple TV uses HA2ATV Virtual Doorbell to show notifications.

## Limits

- **One notification at a time.** A new notification waits until the one on screen has left. While someone reads one full screen, the next waits up to two minutes longer. Those that waited appear together, in a list of up to four.
- **Other doorbells.** HA2ATV Notifications won't interfere with your existing doorbell integrations. HA2ATV Virtual Doorbell is a separate accessory in Apple Home, with its own notification settings. Your other doorbells keep their settings and automations.
- **Waiting notifications.** Up to 20 can wait their turn. Any more do not appear on Apple TV. Those from automations still leave a copy in Notifications.
- **Restarts.** Notifications still waiting when Home Assistant restarts appear once it is running again, if they are less than an hour old. Camera pictures are not kept, so those notifications appear with their text only. If Home Assistant restarts in the few minutes after an appliance stops, Appliance finished sends no notification for that cycle.
- **Long messages** are shortened after about 200 characters. Opened full screen, about 800 characters fit. The copy in Notifications has the full text, up to 10,000 characters. Links and pictures in it show as plain text.
- **Emoji** show as the icon when they start the title or message. Others are left out.
- **Full screen** is 1080p, the most HomeKit allows. If Home Assistant runs on a slower computer that cannot keep up, it changes to 720p until the next restart.
- **Alphabets.** Latin, Greek and Cyrillic.
- **Languages.** The settings page and the test notification are in English, Dutch, French, German and Spanish.
- HomePods set to announce doorbells may chime. Change a HomePod's doorbell setting in the Home app.
- Every Apple TV in the home shows notifications. To stop them on one, go to **Settings > AirPlay and Apple Home > Cameras & Doorbells** on that Apple TV and turn off **Doorbell Notifications**. To send some to one Apple TV only, see [Choose the Apple TV](#choose-the-apple-tv).
- Anyone in the room can read notifications on the TV, and anyone in your Apple Home can open the one on screen, with its camera picture. With **Details** set to **In the notification**, the camera picture is also in the picture of HA2ATV Virtual Doorbell in Home Assistant, for everyone who can see that camera. By default that includes Home Assistant's own Notifications.

## What it adds to your system

- **Home Assistant:** a device called HA2ATV Virtual Doorbell with a camera, a doorbell event, a notify entity and a **Send a test notification** button, plus a settings page.
- **HomeKit Bridge:** one entry that offers that camera, and nothing else, to Apple Home on port 21100 or the next free port.
- **Apple Home:** a doorbell camera called HA2ATV Virtual Doorbell.
- **Activity:** each notification sent to Apple TV is listed in Home Assistant's Activity with its text, the time and which Virtual Doorbell showed it. Entries are kept as long as the rest of your history, 10 days by default. Anyone who can open Activity can read them.
- **Storage:** Home Assistant's private `.storage` folder holds the picture of the notification on screen, notifications still waiting to be shown, those held during quiet hours and the category switches.
- **Network:** notifications pass from Home Assistant to Apple Home on your network. Nothing is sent to Nomi Digital.

It uses the HomeKit Bridge and FFmpeg integrations that come with Home Assistant.

## Other ways to install

**With the GitHub link**

1. In Home Assistant, go to **Settings > Marketplace** and select **Add from link**. If Home Assistant asks you to connect GitHub, follow the steps on screen, then select **Add from link** again. The connection only reads public information.
2. Enter `https://github.com/nomi-digital/ha2atv-notifications` and select **Add**. If Home Assistant asks for a type, choose **Integration**.
3. Select **HA2ATV Notifications** in the list, then **Install**. Restart Home Assistant if it asks.

**By copying the files**

Copy `custom_components/ha2atv_notifications` into the `custom_components` folder of your Home Assistant configuration, then restart Home Assistant.

**Start setup**

In Home Assistant, go to **Settings > Devices & services > Add integration** and choose **HA2ATV Notifications**.

## Troubleshooting

If nothing appears on Apple TV:

1. On Apple TV, go to **Settings > AirPlay and Apple Home > Cameras & Doorbells** and check that **Doorbell Notifications** is on for HA2ATV Virtual Doorbell.
2. Open HA2ATV Virtual Doorbell in the Home app. If it has no picture, check that Home Assistant is running and on the same network.
3. Wait a minute, then select **Send a test notification**. A new notification waits until the one on screen has left.

### Separate networks and VLANs

If the Home app stays on "Setting up" and then can't add HA2ATV Virtual Doorbell, a firewall may be blocking the connection.

**Test the connection**

1. On the iPhone or iPad you're pairing with, open Home Assistant.
2. Go to **Settings > Devices & services > HA2ATV Notifications** and select **HA2ATV Notifications settings**.
3. Select **Test connection**.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/test-connection-dark.png">
  <img src="images/test-connection-light.png" width="390" alt="Pair with Apple Home on the settings page: the Test connection button, the result Can't reach Home Assistant, and the TCP and UDP connections to allow on the router">
</picture>

| Result | Next step |
| --- | --- |
| Ready to pair | Add HA2ATV Virtual Doorbell in the Home app |
| Can't reach Home Assistant | Check that the iPhone or iPad is on your home network, then allow the connections listed below the result |

Test connection checks the iPhone or iPad only. Apple TV needs the same access.

**Allow the connection**

mDNS forwarding lets devices find each other. Pairing and video need two more rules:

| Protocol | From | To | Port | Used for |
| --- | --- | --- | --- | --- |
| TCP | iPhone, iPad and Apple TV | Home Assistant | 21100 | Pairing and notifications |
| UDP | Home Assistant and Apple TV, both ways | Each other | Chosen by Apple TV each time | Video |

- **Find the port:** see **Pair with Apple Home** or **Connection** in the settings, or go to **Settings > Devices & services > HomeKit Bridge**. The number follows the name HA2ATV virtual doorbell. If 21100 was in use during setup, it is the next free port. A Virtual Doorbell for one Apple TV has a port of its own, such as 21101.
- **Test in Safari:** for version 1.2 and earlier. With an `https` address, **Test connection** opens the same page. On the iPhone or iPad, open `http://HOME-ASSISTANT-ADDRESS:21100` in Safari, with the IP address of Home Assistant. A short line such as `{"status":-70402}` means the connection works. If the page doesn't load, check the firewall.
- **Docker:** run the Home Assistant container with host networking. Without it, Apple Home can't reach Home Assistant.

### VPNs such as Tailscale

A VPN can send traffic away from your home network and stop pairing.

- **On the iPhone or iPad:** turn the VPN off, pair, then turn it back on. To have Tailscale disconnect at home automatically, use [VPN On Demand](https://tailscale.com/docs/features/client/ios-vpn-on-demand) in the Tailscale app.
- **If you can't turn it off:** pair with another iPhone or iPad that manages the same Apple Home.
- **On the Home Assistant machine:** turn off `accept_routes` in Tailscale, unless you need it.

### Logs and reports

HA2ATV Notifications writes its warnings and errors to the [Home Assistant log](https://www.home-assistant.io/integrations/system_log/), under **Settings > System > Logs**.

Report a problem under [Issues](https://github.com/nomi-digital/ha2atv-notifications/issues).

## Update

If you installed from the Marketplace or with the GitHub link, new versions appear under **Settings > Updates**. Restart Home Assistant after updating. If you copied the files yourself, replace the `ha2atv_notifications` folder with the new one and restart Home Assistant.

### Ready-made automations

Ready-made automations you have set up stay as they are until you update them. In the [settings](#settings), **Update available** appears under each one with a newer version, with what's new.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ready-made-update-dark.png">
  <img src="images/ready-made-update-light.png" width="420" alt="Car charged on the settings page, with Update available, the change, Battery and range update live in full screen, and an Update button">
</picture>

Select **Update**. Every automation you set up from it updates too, and keeps its sensors and settings. Edits you made to the ready-made version itself are replaced.

## Remove

1. In Home Assistant, go to **Settings > Devices & services** and delete HA2ATV Notifications. Its HomeKit Bridge entry, stored picture, waiting notifications and category switches go with it.
2. Go to **Settings > Marketplace** and uninstall HA2ATV Notifications. If you copied the files yourself, delete the `ha2atv_notifications` folder.
3. In the Home app, open the settings of HA2ATV Virtual Doorbell and select **Remove Accessory**. Do the same for each Apple TV you added.
