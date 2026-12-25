# Ship orders: the approved design

Status: built ([#3882](https://github.com/minmatarfleet/minmatar.org/issues/3882), [how it works](../../ship-orders.md)). The screens are the images in this folder. The pilots, prices and orders on them are made up.

A pilot orders fitted doctrine ships to a place, another pilot supplies them, and the ships change hands by one contract in game.

| Image | What it shows |
| --- | --- |
| [order.webp](order.webp) | Order, an order too small to ship, Your orders, and Your orders with nothing on order |
| [supply.webp](supply.webp) | Supply, and the three steps of an order: buy, send, contract |
| [phones.webp](phones.webp) | The same screens on a phone: the total docks at the bottom |
| [today.webp](today.webp) | How it went before |

## What differs from the images

| Part | Image | Built | Why |
| --- | --- | --- | --- |
| Deliver to | In the tabs' row | Over the total, in the filters' row | The place reloads the prices, so it sits with the picker |
| Contract the ships | To, price, place | Also the expiration, and a button that copies the name | The game asks for all four |
| An order taken by mistake | Nothing | "Give this order back" | Without it the buyer waits for nobody |
| Who can see it | A setting and a link to it | A list of characters at the bottom of the page, for superusers | The owner asked for it to work as campaigns do: "I can add characters to it" |
| A wrong contract | Nothing | A red line that says what to change | The buyer only hears of a contract they can accept |
