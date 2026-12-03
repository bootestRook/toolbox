PBZ Auto Defense  v1.1
======================

A UE4SS Lua mod for Phantom Blade Zero (PC, Steam).

  * Auto perfect parry: normal and blue attacks are parried for you, and every
    parry counts as a Perfect Deflect. With perfect deflect on, boss "black
    flash" attacks are perfect-deflected as well (no guard break).
  * Auto perfect dodge: red (unblockable) attacks are perfect-dodged for you.
  * Sat Khi keeps recovering while the mod holds your guard up (see KNOWN
    ISSUE below).

Everything goes through the game's own systems (its deflect input, its
perfect-dodge ability, its own debug "always perfect" state). No memory
patching, no save editing, and nothing is written to your save.


WHAT'S NEW IN 1.1
-----------------
* Auto parry now presses the game's own deflect input (IA_Deflect) instead of
  starting the deflect ability directly.
* Sat Khi recovery: the perfect-deflect state keeps your character in a guard
  stance, and in a guard stance the game drains Sat Khi instead of recovering
  it. The mod now gives back the normal recovery (about a third of your max per
  second, starting one second after you last spent Sat Khi). It only does this
  while the mod's perfect deflect holds the guard and you are not holding the
  block key yourself.
* Black flash attacks: confirmed perfect-deflected with perfect deflect on.
* Short on-screen message when you press F7 / F8 / F9 (English or Vietnamese,
  see "lang" below).
* "debug" setting: off by default. Turn it on only if you want to send a
  detailed log with a bug report.
* New file Scripts\toast.lua (the on-screen message). Keep it next to main.lua.


REQUIREMENTS
------------
1. Phantom Blade Zero, Steam version.
   Tested on Steam build 26266538 (PBZ.exe CL-301524_JKS-17219, Unreal Engine 5.7).
2. UE4SS v3.0.1 set up for Phantom Blade Zero.
   The standard UE4SS download does NOT find this game's engine data on its own.
   It needs a MemberVariableLayout.ini and signature files made for PBZ.
   Use the "PBZ UE4SS (preconfigured)" package from this page (optional files),
   or any other UE4SS setup that already works with PBZ.

Nothing else is needed. You do not need Cheat Engine or a trainer.


INSTALLATION
------------
1. Open the game folder that contains the real executable:
     <Steam library>\steamapps\common\PBZ\platform\steam\
   (the folder with PBZ.exe in it, not the top-level PBZ folder)

2. Install UE4SS if you do not have it yet:
   extract the "PBZ UE4SS (preconfigured)" archive into that folder.
   You should then have:
     platform\steam\dwmapi.dll
     platform\steam\ue4ss\UE4SS.dll
     platform\steam\ue4ss\Mods\...

3. Extract this archive into the same folder (platform\steam\).
   You should then have:
     platform\steam\ue4ss\Mods\pbz-auto-defense\enabled.txt
     platform\steam\ue4ss\Mods\pbz-auto-defense\auto_defense.txt
     platform\steam\ue4ss\Mods\pbz-auto-defense\Scripts\main.lua
     platform\steam\ue4ss\Mods\pbz-auto-defense\Scripts\toast.lua

4. Start the game and load your save. About a second after you are in the
   world, the mod is active. Check auto_defense_log.txt (see below) if you want
   to confirm it.

Updating from 1.0: extract over the old folder and let it overwrite. Your old
auto_defense.txt is replaced with the new one, which has the new settings.

The mod is enabled by the enabled.txt file in its folder. You do not need to
edit mods.txt.


CONTROLS
--------
  F7   Perfect deflect on / off
  F8   Auto dodge: off -> red -> all
  F9   Auto parry on / off

Default: perfect ON, dodge "red", parry ON.

The keys work while the game window is focused. Your choices are saved to
auto_defense.txt and kept for the next session.

Dodge modes:
  off  no auto dodge
  red  dodge only red (unblockable) attacks; recommended together with auto parry
  all  dodge every attack, including the ones auto parry would take


SETTINGS FILE (auto_defense.txt)
--------------------------------
  perfect = on          on / off
  perfect_mode = always always (recommended) / window (experimental: loses the
                        perfect result, do not use)
  dodge = red           off / red / all
  parry = on            on / off
  parry_method = key    key (recommended) / ability (1.0 behaviour)
  lang = en             on-screen text: en / vi
  debug = off           on: writes attacks_log.txt and enables F6 (snapshot of
                        active abilities). Costs some performance.
  dodge_attacks =       experimental, leave empty

You can edit it with the game closed, or use the hotkeys in game.


KNOWN ISSUE: GUARD STAYS UP
---------------------------
After the first auto parry, your character keeps standing in guard (block
stance) instead of lowering it. The game thinks the block key is still held
after the mod's key press. It is harmless:
  * parries and perfect deflects keep working,
  * Sat Khi keeps recovering (the mod gives the recovery back, see above),
  * you can still attack, dodge and use skills.
To lower the guard, press and release your block key once yourself.

Several ways of releasing the guard from inside the mod were tried; each one
either did nothing or made the guard go down and straight back up in a loop.
A fix may come in a later version.


HOW IT WORKS
------------
* Perfect deflect: the mod adds the game's own debug tag
  CharacterState.EditorDebug.Deflect.AlwaysPerfect to your character, so the game
  scores every deflect it accepts as Perfect. Turning it off (F7) removes only
  the tag the mod added.
* Auto parry and auto dodge: every frame the mod asks your character's Deflect
  Component which incoming attack lands next (GetNearestValidReceivedFrame).
  The game keeps deflectable attacks (normal, blue) and dodge-only attacks (red)
  apart. Just before the hit lands:
    - parry: the mod presses the deflect input (IA_Deflect) through Enhanced
      Input, like your own key press
    - dodge: Ability.Action.Hun.PerfectDodge with the IA_Dodge input; if the
      game refuses, the dodge input is pressed instead
  The game still runs its normal checks. If you are in the middle of another
  action it can refuse, and then that hit is not avoided.
* Sat Khi: read from and written to your character's attribute set
  (BasicAttributeSet.Shachi), never above your current maximum.


LOG FILE
--------
ue4ss\Mods\pbz-auto-defense\auto_defense_log.txt is cleared every time the game
starts. It shows:
  loaded v1.1: ...                                   the mod started
  perfect: AddLooseGameplayTag -> true ...           perfect deflect is active
  parry: tapping IA_Deflect                          auto parry is using the key
  dodge(red) ... true                                a red attack dodged
  ... false / error                                  the game refused, or a problem
With debug = on, attacks_log.txt also gets a timeline of every announced hit,
the mod's reaction and every health drop.


KNOWN LIMITATIONS
-----------------
* The guard stays up after the first auto parry (see above).
* Built and tested against one game build. A game update can rename the
  abilities, input actions, tags or attributes it uses. If parries or dodges
  stop working, the log will show false or error lines.
* Tested against regular enemies and the boss Yu Cong. Not every boss or every
  weapon type has been tested.
* Single player only.


COMPATIBILITY
-------------
* Cheat Engine tables with "Auto Guard" / "Auto Parry": turn those off.
  Auto Guard forces normal (non-perfect) deflect results, and running both does
  the same job twice.
* Trainers with their own perfect deflect / auto dodge options (for example
  GlossTrainer): do not use them at the same time.
* Other UE4SS mods: no known conflicts.


UNINSTALL
---------
Delete the folder  ue4ss\Mods\pbz-auto-defense.
Nothing is stored in your save.


TROUBLESHOOTING
---------------
* No auto_defense_log.txt at all: UE4SS is not loading. Check that dwmapi.dll is
  next to PBZ.exe in platform\steam\, and look at ue4ss\UE4SS.log.
* Log shows "loaded" but nothing else: you have not entered the world yet, or
  the save is still loading.
* "perfect: ... error" or "parry ... error" lines: the game build is probably
  different from the tested one. Post the log in the Bugs tab.
* No on-screen message on F7/F8/F9: check that Scripts\toast.lua is there. The
  log then says "on-screen text off". The hotkeys still work.
* Game crash: post ue4ss\UE4SS.log and the newest crash_*.dmp file from the
  ue4ss folder.


CREDITS
-------
* UE4SS team (RE-UE4SS, MIT license).
* GlossTrainer by GlossMod (GPL): its Phantom Blade Zero adapter documents the
  AlwaysPerfect tag and the perfect-dodge entry points this mod uses. No code
  from it is included.
