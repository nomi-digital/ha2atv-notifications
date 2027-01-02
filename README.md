# <picture><img src="docs/images/logo.png" width="44" height="44" alt="" align="top"></picture> HA2ATV Notifications

**Home Assistant notifications for Apple TV**

[![Latest release](https://img.shields.io/github/v/release/nomi-digital/ha2atv-notifications?label=release)](https://github.com/nomi-digital/ha2atv-notifications/releases/latest) [![Home Assistant 2026.12 or later](https://img.shields.io/badge/Home%20Assistant-2026.12%2B-blue)](#set-up) [![Listed in the Marketplace](https://img.shields.io/badge/Marketplace-listed-blue)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=nomi-digital&repository=ha2atv-notifications&category=integration) [![MIT License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

A free Home Assistant 'Virtual Doorbell' integration that brings your chosen notifications to Apple TV, over whatever you are watching. The HA2ATV app is not required.

[Setup with pictures](https://ha2atv.info/notifications/) · [Guide](docs/guide.md) · [MIT License](LICENSE)

![Apple TV 4K and its remote with two TV screens. In front, three notifications over a paused movie open to full screen: Car charged with the battery in a ring, a song with its album art and live progress, and Washer with a graph of the power used. Behind, the tvOS Home Screen with a trash collection notification.](docs/images/tv-details.webp)

## <picture><img src="docs/images/icon-updates.svg" width="34" height="24" alt="" align="top"></picture>Updates

**1.5** · January 2, 2027

- **Now playing:** song title, artist and album art, with live progress in full screen. See [ready-made automations](docs/guide.md#ready-made-automations)
- **Live full screen:** graphs, battery levels, range and minutes open, updated while you watch. See [live updates](docs/guide.md#live-updates)
- **Pictures and emoji:** a person's photo, album art or an emoji in place of the icon. See [pictures and emoji](docs/guide.md#pictures-and-emoji)
- **Sharper full screen:** 1080p, up from 720p
- **Ready-made automation updates:** see what's new and select **Update**. Your sensors and settings stay. See [update](docs/guide.md#update-ready-made-automations)

<details>
<summary>Earlier versions</summary>

**1.4** · January 1, 2027

- **Ready-made automations:** six to set up in settings. See [ready-made automations](docs/guide.md#ready-made-automations)
- **Quiet hours:** notifications held overnight, then shown as one list in the morning. See [quiet hours](docs/guide.md#quiet-hours)
- **Graphs:** up to 24 hours of any numeric sensor, full screen. See [graphs](docs/guide.md#graphs)
- **Three values:** a layout with the first value larger

**1.3** · December 31, 2026

- **Test connection:** a button in settings that checks whether your iPhone or iPad can reach Home Assistant. See [separate networks and VLANs](docs/guide.md#separate-networks-and-vlans)
- **Pairing status:** paired or not paired with Apple Home
- **Router settings:** the exact ports and address to allow through a firewall

**1.2** · December 30, 2026

- **Full-screen details:** values as a ring, bars or tiles, and longer text in full. See [details](docs/guide.md#details)
- **Camera pictures:** a picture from any Home Assistant camera
- **Taller notifications:** more room for longer messages, and more space in lists

**1.1** · December 29, 2026

- **Repeat until dismissed:** urgent notifications every minute for up to 30 minutes, until someone opens or closes them
- **Stop repeating a notification:** an action that ends the repeats from an automation

**1.0** · December 29, 2026

- First release

</details>

[All release notes](https://github.com/nomi-digital/ha2atv-notifications/releases) · [How to update](docs/guide.md#update)

## <picture><img src="docs/images/icon-how.svg" width="34" height="24" alt="" align="top"></picture>How it works

Apple TV can [show a notification when a doorbell rings](https://support.apple.com/guide/tv/monitor-cameras-run-scenes-apple-home-tab-atvb90537bb0/tvos) in Apple Home, on tvOS 14 or later. HA2ATV Notifications uses this feature for Home Assistant notifications and automations. No doorbell or camera needed.

Each message appears as the camera picture of HA2ATV Virtual Doorbell, so tvOS adds "Someone is at the door" below it. Home Assistant's own [HomeKit Bridge](https://www.home-assistant.io/integrations/homekit/) passes messages to Apple Home on your network, with no cloud relay.

> [!WARNING]
> Do not rely on HA2ATV Notifications for smoke, carbon monoxide, security or medical alarms. Notifications can be delayed or missed.

## <picture><img src="docs/images/icon-setup.svg" width="34" height="24" alt="" align="top"></picture>Set up

You need:

- Home Assistant 2026.12 or later
- Apple TV in the same Apple Home, set up as a home hub
- iPhone or iPad on the same network as Home Assistant, or on [a separate network set up for pairing](docs/guide.md#separate-networks-and-vlans)

1. **Install from the Marketplace.** In Home Assistant, go to **Settings > Marketplace** and search for **HA2ATV Notifications**. Accept the warning if one appears. If Home Assistant asks you to connect GitHub, follow the steps on screen, then search again. Select **Install**, then restart Home Assistant if it asks.

   <a href="https://my.home-assistant.io/redirect/marketplace_repository/?owner=nomi-digital&amp;repository=ha2atv-notifications&amp;category=integration"><img src="docs/images/open-in-marketplace.svg" width="380" alt="Open in Marketplace, my.home-assistant.io/redirect/marketplace_repository"></a>

2. **Start setup.** Open the setup window below. To show only notifications from automations, turn off **Show Home Assistant notifications**. Select **Submit**.

   <a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=ha2atv_notifications"><img src="docs/images/start-setup.svg" width="380" alt="Start setup, my.home-assistant.io/redirect/config_flow_start"></a>

3. **Add HA2ATV Virtual Doorbell to your Apple Home.** In Home Assistant, open **Notifications** at the bottom of the sidebar. In the Home app on your iPhone or iPad, tap **+ > Add Accessory** and scan the code in the HomeKit Pairing message. The Home app on a Mac can't add accessories. Apple Home shows a certification warning for every accessory added through HomeKit Bridge. Select **Add Anyway**. If the Home app stays on "Setting up", [test the connection](docs/guide.md#separate-networks-and-vlans). Then, on Apple TV, go to **Settings > AirPlay and Apple Home > Cameras & Doorbells** and check that **Doorbell Notifications** is on for HA2ATV Virtual Doorbell.
4. **Test.** Go to **Settings > Devices & services > HA2ATV Notifications**, select **HA2ATV Notifications settings**, then **Send a test notification**. Apple TV shows "Test notification: Notifications are working".

Notifications may also appear on iPhone, iPad and Mac. To keep them on Apple TV only, [mute HA2ATV Virtual Doorbell](docs/guide.md#mute-ha2atv-virtual-doorbell-on-other-devices).

## <picture><img src="docs/images/icon-bell.svg" width="34" height="24" alt="" align="top"></picture>Notifications you already have

New messages in Home Assistant's **Notifications** appear on Apple TV with no extra setup:

- **From integrations:** such as Broadlink asking you to press a button while it learns a remote
- **From your automations:** notifications created with the action [Create persistent notification](https://www.home-assistant.io/actions/persistent_notification.create/)

To choose what appears, see [categories](docs/guide.md#categories) and [settings](docs/guide.md#settings).

## <picture><img src="docs/images/icon-automation.svg" width="34" height="24" alt="" align="top"></picture>Ready-made automations

Go to **Settings > Devices & services > HA2ATV Notifications** and select **HA2ATV Notifications settings**. Under **Ready-made automations**, select **Set up** beside an automation, choose its settings, then select **Save**.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ready-made-dark.png">
  <img src="docs/images/ready-made-light.png" width="420" alt="Ready-made automations on the settings page, each with a Set up button: Appliance finished, Low batteries, Car charged, Left open, Camera picture, Now playing and Reminder">
</picture>

**Now playing:** album art and live progress

<img src="docs/images/details-playing.webp" width="720" alt="A song notification with its album art over a paused movie. It opens full screen to show the album art, song, artist, album and room, with a progress bar that moves as the song plays">

See [what each one needs](docs/guide.md#ready-made-automations).

## <picture><img src="docs/images/icon-automation.svg" width="34" height="24" alt="" align="top"></picture>Write your own automation

In the automation editor, add the action **Show a notification on Apple TV**, or use YAML:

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

Only `message` is required. Add `details` for values or longer text, `graph` for a sensor's history, `camera` for a camera picture, or `picture` for a person's photo or album art. Start the title with an emoji to use it as the icon. Press the TV button on the remote to [open a notification full screen](docs/guide.md#details).

<img src="docs/images/details-car.webp" width="720" alt="A Car charged notification over a paused movie. It opens full screen to show the battery at 80% in a ring, beside range, energy added, cost, charging time and finish time">

<img src="docs/images/emoji.png" width="720" alt="Three notifications with emoji as their icons: a cake for Sam's birthday, a wastebasket for trash collection and a seedling for the kitchen garden">

Use `apple_tv` to send to [one Apple TV](docs/guide.md#choose-the-apple-tv) or several. See [every field](docs/guide.md#notifications-from-automations), [categories](docs/guide.md#categories) and [settings](docs/guide.md#settings).

### Full-screen views

| Live minutes | Graph with values |
| --- | --- |
| <img src="docs/images/details-open.webp" width="400" alt="Garage door, opened full screen on Apple TV: the minutes open count up, then it turns green and shows Closed"> | <img src="docs/images/details-graph.webp" width="400" alt="Washer finished, opened full screen on Apple TV: a graph of the power used, beside the time, energy and cost"> |
| **Three values** | **Quiet hours list** |
| <img src="docs/images/details-three.webp" width="400" alt="Electricity, opened full screen on Apple TV: the cost in large numbers, beside the energy from the grid and from solar"> | <img src="docs/images/quiet-hours-list.webp" width="400" alt="Five notifications from the night in one list, opened full screen on Apple TV: dryer, dishwasher, car, batteries and trash"> |

Automations to copy: [pictures and emoji](docs/guide.md#pictures-and-emoji), [graphs](docs/guide.md#graphs), [three values and more](docs/guide.md#layouts)

## <picture><img src="docs/images/icon-dashboard.svg" width="34" height="24" alt="" align="top"></picture>Your dashboards on Apple TV

[HA2ATV](https://ha2atv.info) is our separate app for Apple TV. HA2ATV Notifications works without the app.

View and control your existing Home Assistant dashboards on Apple TV with the remote.

Select the bell in HA2ATV to read past notifications, and dismiss them one by one or all at once. Notifications from automations, except songs, are included while **Keep a copy in Home Assistant** is on.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ha2atv-app-dark.webp">
  <img src="docs/images/ha2atv-app-light.webp" alt="HA2ATV on Apple TV: a dashboard with three notifications waiting, and the notification list with Dismiss and Dismiss all buttons">
</picture>

[HA2ATV on the App Store](https://apps.apple.com/app/apple-store/id6826436667?pt=129100560&ct=ha2atv-notifications&mt=8) · One-time purchase, every feature included

### More for Apple TV

- [Theatrium](https://theatrium.info): a smart home dashboard for the living room
- [Theatrium Music Visualizer](https://theatrium.info/musicvisualizer/): visuals that move with your music

## <picture><img src="docs/images/icon-privacy.svg" width="34" height="24" alt="" align="top"></picture>Privacy

- Notifications pass from Home Assistant to Apple Home on your network. Nothing is sent to Nomi Digital.
- Anyone in the room can read notifications on the TV.
- Home Assistant's Activity lists the text of each notification sent to Apple TV. See [what it adds to your system](docs/guide.md#what-it-adds-to-your-system).

## <picture><img src="docs/images/icon-help.svg" width="34" height="24" alt="" align="top"></picture>Help

- [Nothing appears on Apple TV](docs/guide.md#troubleshooting)
- [Separate networks and VLANs](docs/guide.md#separate-networks-and-vlans)
- [Limits](docs/guide.md#limits)
- [Update](docs/guide.md#update) or [remove](docs/guide.md#remove)
- [Report a problem](https://github.com/nomi-digital/ha2atv-notifications/issues) with both version numbers, for HA2ATV Notifications and Home Assistant
- [Report a security problem](SECURITY.md) privately

Languages: English, Dutch, French, German and Spanish.

## License and credits

HA2ATV Notifications is released under the [MIT License](LICENSE).

- Text: [Inter](https://rsms.me/inter/), SIL Open Font License
- Icons: [Material Design Icons](https://pictogrammers.com/library/mdi/), Apache License 2.0
- Emoji: [Noto Color Emoji](https://github.com/googlefonts/noto-emoji), SIL Open Font License

HA2ATV Notifications is an independent project, not affiliated with or certified by Apple or the Open Home Foundation.

Home Assistant is a trademark of the Open Home Foundation. Apple, Apple TV, tvOS, Apple Home, HomeKit, HomePod, AirPlay, iPhone, iPad, Mac and App Store are trademarks of Apple Inc.
