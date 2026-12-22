Audit log functionality.

Records significant activities related to users/players and their characters,
especially those related to access controls.

`character_moved` entries record a character changing accounts (added with an EVE login from another account, or
edited in the admin) and name both accounts. When it leaves an account, the People Team channel gets a post too
(`eveonline/helpers/characters/ownership.py`). Filter by **Character moved to another account** in the admin.
