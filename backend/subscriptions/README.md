User Subscriptions
==================
Users can sign up to receive push notifications for events, and the UserSubscription model is how these subscriptions are tracked.

A subscription is accepted only as a browser push subscription: JSON with an `https` endpoint on a browser vendor's
push service (Google FCM, Mozilla, Windows, Apple; `subscriptions/validation.py`) and its keys. The server POSTs to that
endpoint, so nothing else is stored or sent to. A pilot keeps at most 20, and deletes only their own (the website does
it at sign-out).
