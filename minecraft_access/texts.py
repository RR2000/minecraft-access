"""Texts of the pages and of the mails. English is the base language, Italian a translation; both must have the same
keys. Values are trusted HTML; arguments are escaped by t() in the templates. Mail texts are plain text."""

EN = {
    "site": "Minecraft",
    "site_long": "Minecraft · raoulrondinella.dev",
    "skip": "Skip to content",
    "nav_worlds": "Worlds",
    "nav_account": "My accounts",
    "nav_admin": "Panel",
    "nav_requests": "Requests",
    "pending_banner": "Requests waiting for approval: <strong>{n}</strong>. Open them",
    "lang_other": "Italiano",
    "lang_other_code": "it",
    "theme_auto": "Theme: automatic",
    "theme_light": "Theme: light",
    "theme_dark": "Theme: dark",
    "login": "Sign in",
    "signup": "Create an account",
    "logout": "Sign out",
    "footer_rules": "Rules",
    "footer_privacy": "Privacy",
    "footer_faq": "FAQ",
    "footer_home": "raoulrondinella.dev",
    "env_banner": "Test environment ({env}): nothing here is real.",
    "ago": {"now": "just now", "minutes": "{n} minutes ago", "hours": "{n} hours ago"},

    # home
    "home_title": "Raoul's Minecraft",
    "home_lead": "A server for friends: one address, one lobby and several worlds that sleep when nobody plays and "
                 "wake up when you arrive.",
    "address": "Address",
    "address_hint": "Default port, nothing to add. Any other <code>*.raoulrondinella.dev</code> name leads to the same "
                    "place.",
    "copy": "Copy",
    "copied": "Copied",
    "version": "Version",
    "java": "Minecraft Java Edition",
    "lobby": {"online": "Lobby online", "?": "Lobby status not available"},
    "cta_lead": "To play you need a raoulrondinella.dev account (the same sign-in as Raoul's other apps) linked to "
                "your Minecraft name.",
    "cta_account": "Go to my Minecraft accounts",
    "how_h": "How to join",
    "how": [
        "Open <strong>Minecraft Java Edition</strong>: <em>Multiplayer</em> &rsaquo; <em>Add Server</em>, address "
        "<code>{address}</code> (the default port: just the name). In the launcher pick the version shown above.",
        "The first time you land in a <strong>waiting room</strong>: the chat shows <em>Click here to request "
        "access</em>. Click it (or copy the link into your phone's browser): this site opens.",
        "<strong>Sign in</strong> with your raoulrondinella.dev account, or <strong>create one</strong>: afterwards "
        "you are back on the link by yourself. If you play without a Microsoft account (offline) choose a game "
        "password.",
        "Press <strong>Link &lt;your name&gt;</strong>. The page says <em>Request sent</em>, the chat says "
        "<em>Request sent, waiting for approval</em>.",
        "Go back to the game and <strong>wait</strong>: when an approver (Raoul or a friend he trusts) says yes you "
        "are moved to the lobby automatically. The waiting room keeps you for 5 minutes: if you leave first, join "
        "again once it is approved {after}.",
        "In the lobby type <code>/server</code> and click a world. If it is asleep, wait: it wakes up in about 40 "
        "seconds and takes you in.",
        "Offline, from then on: <code>/login &lt;game password&gt;</code>. Back to the lobby: <code>/server lobby</code>.",
    ],
    "how_after_mail": "(you get an e-mail)",
    "how_after_nomail": "(<em>My Minecraft accounts</em> on this site shows it)",
    "worlds_h": "The worlds",
    "worlds_lead": "Each world sleeps after 10 minutes without players and wakes up when someone picks it from the "
                   "lobby, in about 40 seconds (a few minutes the first time after a new Minecraft version).",
    "world_state": {"online": "Online", "asleep": "Asleep", "starting": "Waking up", "off": "Off",
                    "?": "Status not available"},
    "world_players": {"one": "1 player", "many": "{n} players"},
    "command": "Command",
    "state_age": "Status updated {when}.",
    "state_stale": "The server has been quiet for a while: the status may be old.",
    "more_h": "More",

    # sign-in
    "login_h": "Sign in",
    "login_lead": "This site uses the single sign-on of raoulrondinella.dev: one account for all of Raoul's apps.",
    "login_have": "<strong>Already have</strong> a raoulrondinella.dev account (also with GitHub, Google or Apple)?",
    "login_new": "<strong>No account yet?</strong> Create one: you need an e-mail address and a password.",
    "login_for_link": "To link <strong>{name}</strong>, sign in with your account first.",
    "login_unavailable": "The sign-in is not answering right now. Try again in a few minutes.",
    "login_failed": "Signing in did not work. Please try again.",
    "login_unverified": "Your e-mail address is not verified: finish the verification at the sign-in and try again.",

    # game link
    "link_h": "Link {name} to your account",
    "link_lead": "You clicked the link the server gave you in the chat. Link the Minecraft name "
                 "<strong>{name}</strong> to your raoulrondinella.dev account.",
    "link_invalid_h": "Invalid link",
    "link_invalid": "This link is not valid. Copy it again from the game chat, all of it.",
    "link_expired_h": "Link expired",
    "link_expired": "The link lasts 15 minutes and has expired. Join the server again: a new one shows up in the chat.",
    "link_used_h": "Link already used",
    "link_used": "This link has already been used. If you need it, join the server again for a new one.",
    "link_kind": "Account type",
    "link_premium": "Original (Microsoft)",
    "link_premium_hint": "The server checked your account with Mojang: no password to choose.",
    "code_h": "Code from Minecraft Bedrock",
    "code_lead": "Playing from a phone, tablet, console or Windows (Bedrock)? The waiting room shows you a code instead "
                 "of a link: type it here to continue.",
    "code_label": "Code",
    "code_hint": "8 characters, like K7M2-QX4P. The dash and capitals do not matter. It works once, for 10 minutes.",
    "code_go": "Continue",
    "code_wrong": "This code is not valid: it may be mistyped, already used or expired. Join the server again for a "
                  "new one.",
    "code_too_many": "Too many tries. Wait a few minutes, then join the server again for a new code.",
    "kind_bedrock": "Bedrock (Xbox)",
    "link_bedrock": "Bedrock (Xbox account)",
    "link_bedrock_hint": "Your Xbox account proved who you are: no password to choose.",
    "a_bedrock": "Bedrock",
    "link_offline": "Offline",
    "link_offline_hint": "You play with a launcher without an account. Choose a game password: you will use it with "
                         "<code>/login</code> and it protects your name.",
    "pw": "Game password",
    "pw_hint": "At least 8 characters, no spaces. Don't reuse the password of your account or e-mail.",
    "pw2": "Repeat the password",
    "who": "Who are you?",
    "who_hint": "One line so the approvers know you, e.g. \"Marco, Luca's friend\". Optional but it helps.",
    "link_submit": "Link {name}",
    "link_claim_note": "<strong>{name}</strong> is a name we already know: an approver confirms it is you and you get "
                       "your worlds and inventory back.",
    "link_taken": "The name <strong>{name}</strong> is linked to another account. If it is yours, write to Raoul.",
    "link_rejected": "The request for <strong>{name}</strong> was not accepted. If you think it is a mistake, write "
                     "to Raoul.",
    "link_suspended": "The name <strong>{name}</strong> is suspended. Write to Raoul.",
    "link_mine_active": "<strong>{name}</strong> is already linked to your account and active: go ahead and join.",
    "link_mine_pending": "<strong>{name}</strong> is already linked to your account and waiting for approval.",
    "link_not_allowed": "The name <strong>{name}</strong> is not allowed on this server. Play with another Minecraft "
                        "name.",
    "link_check_unavailable": "We cannot check the name <strong>{name}</strong> right now. Try again in a few minutes "
                              "(join the server again for a new link).",
    "done_h": "Request sent",
    "done": "<strong>{name}</strong> is linked to your account and the request is sent. <strong>Go back to "
            "Minecraft and wait</strong>: as soon as an approver says yes you are moved in automatically (the "
            "waiting room keeps you for 5 minutes).",
    "done_mail": "If you leave the game, you get an e-mail when it is approved: then just join again.",
    "done_nomail": "If you leave the game, join again later: <em>My Minecraft accounts</em> on this site shows when "
                   "it is approved. No e-mail from this server.",
    "done_active_h": "Done",
    "done_active": "<strong>{name}</strong> is active. Go back to Minecraft: if you are still in the waiting room you "
                   "are moved to the lobby in a few seconds, otherwise just join again.",
    "done_offline": "Next time you join, type <code>/login &lt;game password&gt;</code>.",

    # my accounts
    "account_h": "My Minecraft accounts",
    "account_lead": "The Minecraft names linked to your raoulrondinella.dev account ({email}).",
    "account_none": "No names linked yet.",
    "name_state": {"reserved": "Reserved", "requested": "Waiting for approval", "active": "Active",
                   "rejected": "Not accepted", "suspended": "Suspended"},
    "kind_premium": "Original",
    "kind_offline": "Offline",
    "operator": "Operator",
    "change_pw": "Change the game password",
    "pw_save": "Save the password",
    "pw_saved": "Game password changed: it works from your next <code>/login</code>.",
    "cancel_request": "Cancel the request for {name}",
    "request_cancelled": "Request cancelled.",
    # Bedrock and Java as one player
    "bl_java_also": "Also played from Bedrock as <strong>{bedrock}</strong>.",
    "bl_plays_as": "Plays as <strong>{java}</strong>: the same player as on Java (inventory, position, experience).",
    "bl_separate": "Separate {bedrock} from {java}",
    "bl_separate_confirm": "Separate {bedrock} from {java}? From the next join {bedrock} is a player of its own again, "
                           "with what it had before the link.",
    "bl_not_seen_hint": "To play this Bedrock name as one of your Java names, join the server once from Bedrock, then "
                        "come back here.",
    "bl_choose": "Play {bedrock} as one of your Java names",
    "bl_choose_hint": "Only your active Java names that no other Bedrock name plays as. The next page says what "
                      "happens before anything changes.",
    "bl_next": "Continue",
    "bl_no_java_hint": "To play this Bedrock name as a Java one, you need an active Java name of yours that no other "
                       "Bedrock name plays as.",
    "bl_h": "Play {bedrock} as {java}",
    "bl_lead": "From your next join from Bedrock, <strong>{bedrock}</strong> enters the worlds as <strong>{java}"
               "</strong>: the same player as on Java, with the same UUID.",
    "bl_java_progress": "You get the inventory, position, experience and permissions of <strong>{java}</strong> (operator "
                        "too). What you do from Bedrock is progress of {java}, on Java as well.",
    "bl_bedrock_kept": "What <strong>{bedrock}</strong> has now in the worlds (inventory, position, experience) is not "
                       "moved and not deleted: it stays apart, unused, and comes back if you separate the two names.",
    "bl_java_side_premium": "On Java nothing changes for {java}: you still join with your Microsoft account.",
    "bl_java_side_offline": "On Java nothing changes for {java}: the game password stays and Java still asks for "
                            "<code>/login</code>. From Bedrock your Xbox account is enough, no password.",
    "bl_one_at_a_time": "{java} plays from one place at a time: while it is in the game from Java, a join from Bedrock "
                        "is refused, and the other way round.",
    "bl_skin": "From Bedrock the others see the default skin, not your Bedrock one.",
    "bl_rejoin": "If you are in the game as {bedrock} right now, you are disconnected: join again.",
    "bl_confirm": "Link {bedrock} to {java}",
    "bl_cancel": "Cancel",
    "bl_done": "Done: from the next join from Bedrock, {bedrock} plays as {java}.",
    "bl_separated": "{bedrock} is separated from {java}: from the next join it is a player of its own again.",
    "bl_not_yours": "That link is not possible: both names must be yours.",
    "bl_kinds": "That link is not possible: it joins a Bedrock name to a Java name.",
    "bl_not_active": "That link is not possible: both names must be active (approved).",
    "bl_not_seen": "Join the server once from Bedrock with this name first, then link it.",
    "bl_already": "This Bedrock name already plays as a Java name: separate it first.",
    "bl_java_taken": "Another Bedrock name already plays as that Java name: separate it first.",
    "add_h": "Add a name",
    "add_lead": "It starts in the game: join the server with the name you want to add and click the link in the chat, "
                "in a browser where you are already signed in here.",
    "add_name": "Minecraft name",
    "add_name_hint": "3 to 16 characters: letters, digits and underscore.",
    "add_show": "Show me how",
    "add_steps": "Open Minecraft and join <code>{address}</code> as <strong>{name}</strong>. The link shows up in "
                 "the chat: open it here and confirm.",
    "account_profile": "Your account",
    "account_manage": "E-mail, password and sign-in methods of your account are managed at the single sign-on.",
    "account_manage_link": "Manage your account",

    # password reset
    "reset_h": "New game password for {name}",
    "reset_lead": "Raoul sent you this link to reset the game password of <strong>{name}</strong>.",
    "reset_invalid": "The link is not valid or has expired (it lasts 24 hours). Ask Raoul for a new one.",
    "reset_not_yours": "This name is not linked to the account you signed in with. Sign out and use the right one.",

    # decisions (approvers)
    "decide_h": "Request for {name}",
    "decide_kind": {"new": "New name", "claim": "Claims a known name"},
    "decide_note": "Who is it",
    "decide_none": "(none)",
    "decide_account": "Account",
    "decide_names": "Other names of this person",
    "decide_when": "Requested on {when}",
    "approve": "Approve",
    "reject": "Reject",
    "decide_confirm": "Confirm?",
    "decide_done_ok": "Approved: <strong>{name}</strong> can join.",
    "decide_done_ko": "Rejected: <strong>{name}</strong> does not join.",
    "decide_closed_by": "This request was already {state} by {who}.",
    "decide_not_yours": "This link is for another approver. Sign in with the account that received the e-mail.",
    "decide_invalid": "The link is not valid or has expired (it lasts 7 days). Pending requests are in the panel.",
    "req_state": {"pending": "pending", "approved": "approved", "rejected": "rejected", "cancelled": "cancelled"},

    # rules, privacy, FAQ
    "rules_h": "Rules",
    "rules": [
        "Don't destroy other people's builds, don't take from their chests.",
        "No cheating clients (fly, x-ray, kill aura...).",
        "Be nice in the chat. Whoever breaks the rules loses access.",
        "One account each: the names linked to your account are yours, don't lend them.",
    ],
    "privacy_h": "Privacy",
    "privacy": [
        "<strong>Account</strong>: from the single sign-on we get an identifier, your e-mail address and the name in "
        "your profile. The e-mail is only used to tell you about the approval and for the game password.",
        "<strong>Minecraft names</strong>: name, account type, status, date; for offline names the game password only "
        "hashed (BCrypt), never in clear text: nobody can read it, not even Raoul.",
        "<strong>Requests</strong>: the \"who are you?\" line, the date and who approved it.",
        "<strong>Game server</strong>: who is online and in which world; refused logins with the name and a fingerprint "
        "of the address (not the address), for 30 days.",
        "The site does not store your IP address: it stays in memory for at most one hour to limit abuse.",
        "No ads, no analytics, one technical cookie for the session (and one for the language). The data stays on "
        "Raoul's computers at home.",
        "Want to see or delete your data? Write to Raoul.",
    ],
    "faq_h": "FAQ",
    "faq": [
        ("I don't see the link in the chat.", "Open the chat with <kbd>T</kbd>. If it is not there, leave and join "
         "again: the link lasts 15 minutes and a new one comes at every join."),
        ("I clicked the link but it opened on the wrong computer.", "Copy it and open it wherever you like (your phone "
         "too): it works until you use it, 15 minutes at most."),
        ("I confirmed but left the game before the approval.", "Nothing is lost: the request stays. Join again "
         "once it is approved: <em>My Minecraft accounts</em> on this site shows it."),
        ("Original or offline?", "Original: you bought Minecraft and sign in with a Microsoft account, the server "
         "checks it by itself. Offline: you use a launcher without an account; your game password protects your name."),
        ("I forgot my game password.", "If you are signed in here: <em>My accounts</em> &rsaquo; <em>Change the game "
         "password</em>. Otherwise write to Raoul: he sends you a link to reset it."),
        ("It says \"version\" or \"incompatible\".", "In the launcher pick the version shown at the top of the page."),
        ("The world doesn't wake up.", "Wait in the lobby up to a couple of minutes (longer the first time after a new "
         "version). Then try <code>/server</code> again and tell Raoul."),
        ("I played here before.", "Your name is reserved: link it and an approver confirms it is you. You get your "
         "worlds and inventory back."),
        ("Can I have more names?", "Yes: link each name from the game, one at a time."),
    ],

    # errors and form problems
    "err_h": "Something went wrong",
    "err": {400: "Bad request.", 403: "You can't do that from here. Reload the page and try again.",
            404: "Page not found.", 405: "Method not allowed.", 410: "This link no longer works.",
            413: "Too much data.", 429: "Too many requests from this address: wait a few minutes and try again.",
            500: "Server error. Try again shortly.", 503: "Service unavailable. Try again shortly."},
    "back_home": "Back to the start",
    "pw_short": "The password needs at least 8 characters.",
    "pw_long": "The password is too long.",
    "pw_space": "The password can't contain spaces.",
    "pw_name": "The password can't be the name.",
    "pw_mismatch": "The two passwords don't match.",
    "who_long": "The message is too long (300 characters at most).",
    "name_invalid": "The name must be 3 to 16 characters: letters, digits and underscore.",

    # mails to players (plain text)
    "mail_ok_subject": "Minecraft: {name} can join",
    "mail_ok": "Hi,\n\nthe name {name} was approved: you can join {address}.\n{offline}\nHave fun!\n{base}\n",
    "mail_ok_offline": "The first time you join, type /login <game password>.\n",
    "mail_ko_subject": "Minecraft: request for {name}",
    "mail_ko": "Hi,\n\nthe request for the name {name} was not accepted.\nIf you think it is a mistake, reply to "
               "Raoul.\n{base}\n",
    "mail_reset_subject": "Minecraft: new game password for {name}",
    "mail_reset": "Hi,\n\nRaoul sends you a link to choose a new game password for {name}:\n\n{link}\n\n"
                  "It lasts 24 hours and works once. The site opens: sign in with your account and choose the "
                  "password.\n",

    # mails to approvers (plain text)
    "mail_req_subject": "Minecraft: {name} asks to join",
    "mail_req": "{name} asks to join the Minecraft server.\n\nName: {name}, {kind}, {what}\nAccount: {who}\n"
                "Who is it: {message}\nOther names: {others}\n\nApprove: {approve}\n\nReject: {reject}\n\n"
                "The links are yours only and last 7 days: they ask you to sign in with your account and to "
                "confirm.\nThe first approver who answers decides: the others get an e-mail.\n"
                "All requests: {panel}\n",
    "mail_req_kind": {"premium": "original (Microsoft)", "offline": "offline"},
    "mail_req_what": {"new": "new name", "claim": "claims a known name"},
    "mail_req_none": "(none)",
    "mail_req_noname": "(no name in the profile)",
    "mail_closed_subject": "Minecraft: {name} already {state} by {who}",
    "mail_closed": "The request of {name} was already {state} by {who}: nothing else to do.\n{panel}\n",
    "mail_invite_subject": "Minecraft: you are an approver",
    "mail_invite": "Hi,\n\nRaoul added you to the approvers of his Minecraft server: when somebody asks to join you get "
                   "an e-mail and you can say yes or no.\n\nSign in (or create the account) with this e-mail "
                   "({email}):\n{link}\n\nYou will only see the requests and who is online.\n",

    # panel
    "a_panel": "Panel",
    "a_nav": {"summary": "Summary", "requests": "Requests", "people": "People and names", "worlds": "Worlds",
              "online": "Online", "security": "Security", "log": "Log", "approvers": "Approvers"},
    "a_alarms": "Alarms",
    "a_no_alarms": "No alarms.",
    "a_alarm_never": "The plugin has never sent its status.",
    "a_alarm_silent": "The plugin has been silent for more than 3 minutes.",
    "a_alarm_failed": "{n} commands failed in the last 24 hours.",
    "a_alarm_stuck": "{n} commands have been waiting for the plugin for more than 5 minutes.",
    "a_alarm_burst": "Burst of refused logins: {n} in 10 minutes (by {by}).",
    "a_stat_pending": "pending requests",
    "a_stat_online": "online",
    "a_stat_worlds": "worlds online",
    "a_stat_active": "active names ({n} people)",
    "a_stat_reserved": "reserved names",
    "a_stat_refused": "refused logins (24 h)",
    "a_worlds": "Worlds",
    "a_latest_events": "Latest events",
    "a_full_log": "Full log",
    "a_when": "When",
    "a_event": "Event",
    "a_name": "Name",
    "a_who": "Who",
    "a_details": "Details",
    "a_nothing": "Nothing.",
    "a_pending": "Pending ({n})",
    "a_no_pending": "No pending requests.",
    "a_account": "Account",
    "a_who_is": "Who is it",
    "a_no_message": "(no message)",
    "a_other_names": "Other names",
    "a_requested": "Requested",
    "a_none": "none",
    "a_approve_x": "Approve {name}",
    "a_reject_x": "Reject {name}",
    "a_closed_recently": "Recently closed",
    "a_outcome": "Outcome",
    "a_by": "By",
    "a_online_now": {"one": "1 player now.", "many": "{n} players now."},
    "a_where": "Where",
    "a_since": "Since",
    "a_actions": "Actions",
    "a_waiting_or_lobby": "waiting room or lobby",
    "a_kick_x": "Kick {name}",
    "a_ban_x": "Ban {name}",
    "a_ban_confirm": "Ban {name}? The name gets suspended.",
    "a_nobody_online": "Nobody online.",
    "a_search_label": "Search by name, e-mail or Minecraft name",
    "a_search": "Search",
    "a_person": "Person",
    "a_email": "E-mail",
    "a_names": "Names",
    "a_last_login": "Last sign-in",
    "a_nobody": "Nobody.",
    "a_unowned_h": "Names without a person",
    "a_unowned_lead": "Reserved: names of the old crowd waiting to be claimed (whoever links one makes a claim that an "
                      "approver confirms). \"Release\" removes the reservation.",
    "a_status": "Status",
    "a_release_x": "Release {name}",
    "a_release_confirm": "Release {name}? Anybody will be able to ask for it.",
    "a_reserve_label": "Reserve names",
    "a_reserve_hint": "One per line (or separated by spaces or commas). Names that already exist stay as they are "
                      "(a reserved name nobody claimed yet takes the new type).",
    "a_reserve_premium": "Original (Microsoft) accounts",
    "a_reserve_premium_hint": "Leave it off for offline names: the server keeps them offline even if a Microsoft "
                              "account has the same name. Reserve original and offline names separately. "
                              "Bedrock names start with a dot (.Gamertag) and are always Xbox accounts.",
    "a_reserve": "Reserve",
    "a_not_verified": "(not verified)",
    "a_role": "Role",
    "a_player": "player",
    "a_created": "Created",
    "a_language": "Language",
    "a_name_source": "Name",
    "a_name_synced": "from the login, read {when}",
    "a_refresh_name": "Read the name from the login now",
    "a_refresh_names": "Read all names from the login now",
    "a_refresh_names_hint": "Names follow the login: they are read again on their own every few minutes.",
    "a_note": "Who is it (note)",
    "a_save": "Save",
    "a_reset_box": "Link for the new password (it lasts 24 hours and works once), also sent by e-mail if the person "
                   "has one:",
    "a_original": "Original",
    "a_offline": "Offline",
    "a_operator": "operator",
    "a_pw_set": "password set",
    "a_pw_none": "no password",
    "a_suspend_x": "Suspend {name}",
    "a_suspend_confirm": "Suspend {name}? The player is also kicked.",
    "a_reactivate_x": "Reactivate {name}",
    "a_op_x": "Make {name} operator",
    "a_deop_x": "Remove operator from {name}",
    "a_op_confirm": "Change operator status of {name}?",
    "a_reset_x": "Reset the password of {name}",
    "a_reset_confirm": "Create a link for a new password of {name}?",
    "a_unlink_x": "Unlink {name}",
    "a_unlink_confirm": "Unlink {name}? It goes back to reserved and the password is deleted.",
    "a_plays_as": "Plays as <strong>{java}</strong> (Bedrock and Java are one player).",
    "a_also_bedrock": "Also played from Bedrock as <strong>{bedrock}</strong>.",
    "a_separate_x": "Separate {name} from {java}",
    "a_separate_confirm": "Separate {name} from {java}? From the next join {name} is a player of its own again.",
    "a_no_names": "No names.",
    "a_requests": "Requests",
    "a_kind": "Kind",
    "a_more": "More",
    "a_merge_with": "Merge with another person",
    "a_merge_h": "Merge {name}",
    "a_merge_lead": "Names and requests of <strong>{name}</strong> ({email}) move to the other person, then "
                    "<strong>{name}</strong> is deleted. The Zitadel account does not change.",
    "a_merge_names": "Names that move: {names}.",
    "a_merge_into": "Merge into",
    "a_next": "Next",
    "a_merge_confirm": "Confirm? <strong>{src}</strong> &rarr; <strong>{dst}</strong> ({email}). There is no undo.",
    "a_merge_do": "Merge and delete {name}",
    "a_cancel": "Cancel",
    "a_no_email": "no e-mail",
    "a_worlds_lead": "Commands are queued for the plugin, which runs them and reports back (below, \"Latest "
                     "commands\").",
    "a_worlds_state": "Status of {when}.",
    "a_worlds_stale": "Status of {when}: old, the plugin is silent.",
    "a_worlds_never": "The plugin has not sent its status yet.",
    "a_players": "{n} players",
    "a_wake": "Wake up",
    "a_sleep": "Sleep",
    "a_backup": "Back up now",
    "a_sleep_confirm": "There are {n} players in {world}: put it to sleep? They go back to the lobby.",
    "a_latest_commands": "Latest commands",
    "a_command": "Command",
    "a_world": "World",
    "a_result": "Result",
    "a_security_lead": "Logins refused by the plugin (wrong password, name not approved, suspended...). The address "
                       "is not stored: \"source\" is a fingerprint, the same for the same address. Deleted after 30 "
                       "days.",
    "a_bursts_h": "Bursts (last hour)",
    "a_bursts_lead": "Burst: at least {n} refusals in 10 minutes from the same source or for the same name. Alarm to "
                     "Home Assistant: {ha}, at most one every 30 minutes.",
    "a_ha_on": "on",
    "a_ha_off": "off (MC_HA_WEBHOOK_ID is empty)",
    "a_no_bursts": "No bursts.",
    "a_ha_test": "Send a test alarm to Home Assistant",
    "a_by_reason": "By reason (7 days)",
    "a_no_refusals": "No refusals.",
    "a_latest_refusals": "Latest refusals",
    "a_reason": "Reason",
    "a_source": "Source",
    "a_count": "How many",
    "a_last": "Last",
    "a_per": "By",
    "a_log_filter_label": "Only this Minecraft name",
    "a_filter": "Filter",
    "a_approvers_lead": "Approvers get every request by e-mail and approve or reject it; they also see who is online, "
                        "nothing else. The first one who answers decides. They are added with their e-mail: they get "
                        "an invitation to sign in (or to create the account) with that e-mail and become approvers at "
                        "their first sign-in.",
    "a_invited": "invited, not signed in yet",
    "a_remove_x": "Remove {email}",
    "a_remove_confirm": "Remove {email} from the approvers?",
    "a_new_approver": "E-mail of the new approver",
    "a_add_invite": "Add and invite",
    # panel notices (flash)
    "f_decided": "{name}: {state}.",
    "f_already": "{name}: already {state} by {who}.",
    "f_kicked": "{name}: kicked.",
    "f_banned": "{name}: banned (suspended) and kicked.",
    "f_invalid_names": "Invalid names, nothing saved: {names}",
    "f_reserved": "Reserved {added} names, {updated} updated ({existing} already there).",
    "f_note": "Note saved.",
    "f_synced": "Names read from the login: {checked} people, {changed} changed, {missing} not found.",
    "f_sync_changed": "Name updated from the login.",
    "f_sync_same": "The name is the same as in the login.",
    "f_sync_missing": "This person is not in the login any more (or not readable): the name stays as it is.",
    "f_sync_unavailable": "The login does not answer: try again in a few minutes.",
    "f_name_done": "{name}: done ({action}).",
    "f_merged": "People merged.",
    "f_world_cmd": "{world}: \"{action}\" queued for the plugin.",
    "f_ha_sent": "Test alarm sent to Home Assistant.",
    "f_ha_off": "Home Assistant is not configured (MC_HA_WEBHOOK_ID).",
    "f_bad_email": "Invalid e-mail.",
    "f_approver_exists": "There is already an approver with this e-mail.",
    "f_approver_added": "Approver added, invitation sent to {email}.",
    "f_approver_removed": "Approver removed.",
}

IT = {
    "site": "Minecraft",
    "site_long": "Minecraft · raoulrondinella.dev",
    "skip": "Vai al contenuto",
    "nav_worlds": "Mondi",
    "nav_account": "I miei account",
    "nav_admin": "Pannello",
    "nav_requests": "Richieste",
    "pending_banner": "Richieste in attesa di approvazione: <strong>{n}</strong>. Aprile",
    "lang_other": "English",
    "lang_other_code": "en",
    "theme_auto": "Tema: automatico",
    "theme_light": "Tema: chiaro",
    "theme_dark": "Tema: scuro",
    "login": "Entra",
    "signup": "Crea un account",
    "logout": "Esci",
    "footer_rules": "Regole",
    "footer_privacy": "Privacy",
    "footer_faq": "Domande frequenti",
    "footer_home": "raoulrondinella.dev",
    "env_banner": "Ambiente di prova ({env}): niente qui è vero.",
    "ago": {"now": "adesso", "minutes": "{n} minuti fa", "hours": "{n} ore fa"},

    "home_title": "Il Minecraft di Raoul",
    "home_lead": "Un server per gli amici: un indirizzo solo, una lobby e tanti mondi che dormono quando nessuno gioca "
                 "e si svegliano quando arrivi.",
    "address": "Indirizzo",
    "address_hint": "Porta di default, niente da aggiungere. Qualunque altro nome <code>*.raoulrondinella.dev</code> "
                    "porta nello stesso posto.",
    "copy": "Copia",
    "copied": "Copiato",
    "version": "Versione",
    "java": "Minecraft Java Edition",
    "lobby": {"online": "Lobby accesa", "?": "Stato della lobby non disponibile"},
    "cta_lead": "Per giocare serve un account raoulrondinella.dev (lo stesso login delle altre app di Raoul) "
                "collegato al tuo nome Minecraft.",
    "cta_account": "Vai ai miei account Minecraft",
    "how_h": "Come si entra",
    "how": [
        "Apri <strong>Minecraft Java Edition</strong>: <em>Multigiocatore</em> &rsaquo; <em>Aggiungi server</em>, "
        "indirizzo <code>{address}</code> (porta di default: basta il nome). Nel launcher scegli la versione scritta qui sopra.",
        "La prima volta finisci in una <strong>sala d'attesa</strong>: in chat compare <em>Clicca qui per chiedere "
        "l'accesso</em>. Cliccalo (oppure copia il link nel browser del telefono): si apre questo sito.",
        "<strong>Entra</strong> con il tuo account raoulrondinella.dev, oppure <strong>creane uno</strong>: dopo "
        "torni da solo sul link. Se giochi senza account Microsoft (offline) scegli una password di gioco.",
        "Premi <strong>Collega &lt;il tuo nome&gt;</strong>. La pagina dice <em>Richiesta inviata</em>, la chat dice "
        "<em>Richiesta inviata, in attesa di approvazione</em>.",
        "Torna nel gioco e <strong>aspetta</strong>: quando un approvatore (Raoul o un amico di cui si fida) dice di "
        "sì vieni portato nella lobby da solo. La sala d'attesa ti tiene 5 minuti: se esci prima, rientra quando è "
        "approvata {after}.",
        "Nella lobby scrivi <code>/server</code> e clicca un mondo. Se il mondo dorme, aspetta: si sveglia in circa "
        "40 secondi e ti porta dentro.",
        "Offline, dalle volte dopo: <code>/login &lt;password di gioco&gt;</code>. Per tornare in lobby: "
        "<code>/server lobby</code>.",
    ],
    "how_after_mail": "(ti arriva una mail)",
    "how_after_nomail": "(lo vedi in <em>I miei account Minecraft</em> su questo sito)",
    "worlds_h": "I mondi",
    "worlds_lead": "Ogni mondo dorme quando è vuoto da 10 minuti e si sveglia quando qualcuno lo sceglie dalla lobby, "
                   "in circa 40 secondi (qualche minuto la prima volta dopo una versione nuova di Minecraft).",
    "world_state": {"online": "Acceso", "asleep": "Dorme", "starting": "Si sveglia", "off": "Spento",
                    "?": "Stato non disponibile"},
    "world_players": {"one": "1 giocatore", "many": "{n} giocatori"},
    "command": "Comando",
    "state_age": "Stato aggiornato {when}.",
    "state_stale": "Il server non si fa sentire da un po': lo stato potrebbe essere vecchio.",
    "more_h": "Altro",

    "login_h": "Entra",
    "login_lead": "Il sito usa il login unico di raoulrondinella.dev: un account solo per tutte le app di Raoul.",
    "login_have": "<strong>Hai già un account</strong> raoulrondinella.dev (anche con GitHub, Google o Apple)?",
    "login_new": "<strong>Non ce l'hai?</strong> Crealo: servono una mail e una password.",
    "login_for_link": "Per collegare <strong>{name}</strong> entra prima con il tuo account.",
    "login_unavailable": "Il login non risponde in questo momento. Riprova tra qualche minuto.",
    "login_failed": "L'accesso non è andato a buon fine. Riprova.",
    "login_unverified": "La tua mail non risulta verificata: completa la verifica dal login e riprova.",

    "link_h": "Collega {name} al tuo account",
    "link_lead": "Hai cliccato il link che il server ti ha dato in chat. Collega il nome Minecraft "
                 "<strong>{name}</strong> al tuo account raoulrondinella.dev.",
    "link_invalid_h": "Link non valido",
    "link_invalid": "Questo link non è valido. Copialo di nuovo dalla chat del gioco, per intero.",
    "link_expired_h": "Link scaduto",
    "link_expired": "Il link vale 15 minuti ed è scaduto. Rientra nel server: in chat ne arriva uno nuovo.",
    "link_used_h": "Link già usato",
    "link_used": "Questo link è già stato usato. Se ti serve, rientra nel server: in chat ne arriva uno nuovo.",
    "link_kind": "Tipo di account",
    "link_premium": "Originale (Microsoft)",
    "link_premium_hint": "Il server ha verificato il tuo account con Mojang: nessuna password da scegliere.",
    "code_h": "Codice da Minecraft Bedrock",
    "code_lead": "Giochi da telefono, tablet, console o Windows (Bedrock)? La sala d'attesa ti mostra un codice invece "
                 "di un link: scrivilo qui per andare avanti.",
    "code_label": "Codice",
    "code_hint": "8 caratteri, come K7M2-QX4P. Trattino e maiuscole non contano. Vale una volta sola, per 10 minuti.",
    "code_go": "Continua",
    "code_wrong": "Questo codice non è valido: forse è scritto male, già usato o scaduto. Rientra nel server per "
                  "averne uno nuovo.",
    "code_too_many": "Troppi tentativi. Aspetta qualche minuto, poi rientra nel server per un codice nuovo.",
    "kind_bedrock": "Bedrock (Xbox)",
    "link_bedrock": "Bedrock (account Xbox)",
    "link_bedrock_hint": "Il tuo account Xbox ha dimostrato chi sei: nessuna password da scegliere.",
    "a_bedrock": "Bedrock",
    "link_offline": "Offline",
    "link_offline_hint": "Giochi con un launcher senza account. Scegli una password di gioco: servirà a "
                         "<code>/login</code> e protegge il tuo nome.",
    "pw": "Password di gioco",
    "pw_hint": "Almeno 8 caratteri, senza spazi. Non usare la password del tuo account o della mail.",
    "pw2": "Ripeti la password",
    "who": "Chi sei?",
    "who_hint": "Una riga per farti riconoscere da chi approva, es. «Marco, amico di Luca». Facoltativo ma aiuta.",
    "link_submit": "Collega {name}",
    "link_claim_note": "<strong>{name}</strong> è un nome che conosciamo già: un approvatore conferma che sei tu e "
                       "ritrovi i tuoi mondi e il tuo inventario.",
    "link_taken": "Il nome <strong>{name}</strong> è collegato a un altro account. Se è tuo, scrivi a Raoul.",
    "link_rejected": "La richiesta per <strong>{name}</strong> non è stata accettata. Se pensi sia un errore, "
                     "scrivi a Raoul.",
    "link_suspended": "Il nome <strong>{name}</strong> è sospeso. Scrivi a Raoul.",
    "link_mine_active": "<strong>{name}</strong> è già collegato al tuo account ed è attivo: entra pure.",
    "link_mine_pending": "<strong>{name}</strong> è già collegato al tuo account e aspetta l'approvazione.",
    "link_not_allowed": "Il nome <strong>{name}</strong> non è ammesso su questo server. Gioca con un altro nome "
                        "Minecraft.",
    "link_check_unavailable": "In questo momento non riusciamo a controllare il nome <strong>{name}</strong>. Riprova "
                              "tra qualche minuto (rientra nel server per un link nuovo).",
    "done_h": "Richiesta inviata",
    "done": "<strong>{name}</strong> è collegato al tuo account e la richiesta è partita. <strong>Torna su "
            "Minecraft e aspetta</strong>: appena un approvatore dice di sì entri da solo (la sala d'attesa ti tiene "
            "5 minuti).",
    "done_mail": "Se esci dal gioco, ti arriva una mail quando è approvata: poi rientra e basta.",
    "done_nomail": "Se esci dal gioco, rientra più tardi: in <em>I miei account Minecraft</em> su questo sito vedi "
                   "quando è approvata. Questo server non manda mail.",
    "done_active_h": "Fatto",
    "done_active": "<strong>{name}</strong> è attivo. Torna su Minecraft: se sei ancora nella sala d'attesa vieni "
                   "portato in lobby in pochi secondi, altrimenti rientra e basta.",
    "done_offline": "Al prossimo ingresso scrivi <code>/login &lt;password di gioco&gt;</code>.",

    "account_h": "I miei account Minecraft",
    "account_lead": "I nomi Minecraft collegati al tuo account raoulrondinella.dev ({email}).",
    "account_none": "Non hai ancora nomi collegati.",
    "name_state": {"reserved": "Riservato", "requested": "In attesa di approvazione", "active": "Attivo",
                   "rejected": "Non accettato", "suspended": "Sospeso"},
    "kind_premium": "Originale",
    "kind_offline": "Offline",
    "operator": "Operatore",
    "change_pw": "Cambia la password di gioco",
    "pw_save": "Salva la password",
    "pw_saved": "Password di gioco cambiata: vale dal prossimo <code>/login</code>.",
    "cancel_request": "Annulla la richiesta per {name}",
    "request_cancelled": "Richiesta annullata.",
    # Bedrock e Java, un solo giocatore
    "bl_java_also": "Si gioca anche da Bedrock come <strong>{bedrock}</strong>.",
    "bl_plays_as": "Gioca come <strong>{java}</strong>: lo stesso giocatore di Java (inventario, posizione, esperienza).",
    "bl_separate": "Separa {bedrock} da {java}",
    "bl_separate_confirm": "Separare {bedrock} da {java}? Dal prossimo ingresso {bedrock} torna un giocatore a sé, con "
                           "quello che aveva prima del collegamento.",
    "bl_not_seen_hint": "Per giocare questo nome Bedrock come uno dei tuoi nomi Java, entra una volta nel server da "
                        "Bedrock, poi torna qui.",
    "bl_choose": "Gioca {bedrock} come uno dei tuoi nomi Java",
    "bl_choose_hint": "Solo i tuoi nomi Java attivi che nessun altro nome Bedrock usa già. La pagina seguente dice cosa "
                      "succede prima di cambiare qualcosa.",
    "bl_next": "Continua",
    "bl_no_java_hint": "Per giocare questo nome Bedrock come un nome Java serve un tuo nome Java attivo che nessun altro "
                       "nome Bedrock usa già.",
    "bl_h": "Gioca {bedrock} come {java}",
    "bl_lead": "Dal prossimo ingresso da Bedrock, <strong>{bedrock}</strong> entra nei mondi come <strong>{java}"
               "</strong>: lo stesso giocatore di Java, con lo stesso UUID.",
    "bl_java_progress": "Hai l'inventario, la posizione, l'esperienza e i permessi di <strong>{java}</strong> (anche "
                        "operatore). Quello che fai da Bedrock vale per {java}, anche su Java.",
    "bl_bedrock_kept": "Quello che <strong>{bedrock}</strong> ha adesso nei mondi (inventario, posizione, esperienza) "
                       "non si sposta e non si cancella: resta da parte, inutilizzato, e torna se separi i due nomi.",
    "bl_java_side_premium": "Su Java per {java} non cambia niente: entri sempre con il tuo account Microsoft.",
    "bl_java_side_offline": "Su Java per {java} non cambia niente: la password di gioco resta e Java chiede sempre "
                            "<code>/login</code>. Da Bedrock basta il tuo account Xbox, senza password.",
    "bl_one_at_a_time": "{java} gioca da un posto alla volta: mentre è in gioco da Java, l'ingresso da Bedrock è "
                        "rifiutato, e viceversa.",
    "bl_skin": "Da Bedrock gli altri vedono la skin predefinita, non la tua di Bedrock.",
    "bl_rejoin": "Se adesso sei in gioco come {bedrock}, vieni disconnesso: rientra.",
    "bl_confirm": "Collega {bedrock} a {java}",
    "bl_cancel": "Annulla",
    "bl_done": "Fatto: dal prossimo ingresso da Bedrock, {bedrock} gioca come {java}.",
    "bl_separated": "{bedrock} è separato da {java}: dal prossimo ingresso torna un giocatore a sé.",
    "bl_not_yours": "Collegamento non possibile: i due nomi devono essere tuoi.",
    "bl_kinds": "Collegamento non possibile: si collega un nome Bedrock a un nome Java.",
    "bl_not_active": "Collegamento non possibile: i due nomi devono essere attivi (approvati).",
    "bl_not_seen": "Prima entra una volta nel server da Bedrock con questo nome, poi collegalo.",
    "bl_already": "Questo nome Bedrock gioca già come un nome Java: prima separalo.",
    "bl_java_taken": "Un altro nome Bedrock gioca già come quel nome Java: prima separalo.",
    "add_h": "Aggiungi un nome",
    "add_lead": "Si parte dal gioco: entra nel server con il nome che vuoi aggiungere e clicca il link che compare "
                "in chat, da un browser dove sei già entrato qui.",
    "add_name": "Nome Minecraft",
    "add_name_hint": "Da 3 a 16 caratteri: lettere, numeri e trattino basso.",
    "add_show": "Mostrami come",
    "add_steps": "Apri Minecraft e entra in <code>{address}</code> con il nome <strong>{name}</strong>. In chat "
                 "compare il link: aprilo qui e conferma.",
    "account_profile": "Il tuo account",
    "account_manage": "Mail, password e accessi del tuo account si gestiscono nel login unico.",
    "account_manage_link": "Gestisci il tuo account",

    "reset_h": "Nuova password di gioco per {name}",
    "reset_lead": "Raoul ti ha mandato questo link per reimpostare la password di gioco di <strong>{name}</strong>.",
    "reset_invalid": "Il link non è valido o è scaduto (vale 24 ore). Chiedine uno nuovo a Raoul.",
    "reset_not_yours": "Questo nome non è collegato all'account con cui sei entrato. Esci ed entra con quello giusto.",

    "decide_h": "Richiesta di {name}",
    "decide_kind": {"new": "Nome nuovo", "claim": "Rivendica un nome conosciuto"},
    "decide_note": "Chi è",
    "decide_none": "(nessuno)",
    "decide_account": "Account",
    "decide_names": "Altri nomi di questa persona",
    "decide_when": "Richiesta del {when}",
    "approve": "Approva",
    "reject": "Rifiuta",
    "decide_confirm": "Confermi?",
    "decide_done_ok": "Approvata: <strong>{name}</strong> può entrare.",
    "decide_done_ko": "Rifiutata: <strong>{name}</strong> non entra.",
    "decide_closed_by": "Questa richiesta è già stata {state} da {who}.",
    "decide_not_yours": "Questo link è per un altro approvatore. Entra con l'account a cui è arrivata la mail.",
    "decide_invalid": "Il link non è valido o è scaduto (vale 7 giorni). Le richieste aperte sono nel pannello.",
    "req_state": {"pending": "in attesa", "approved": "approvata", "rejected": "rifiutata", "cancelled": "annullata"},

    "rules_h": "Regole",
    "rules": [
        "Niente distruzione delle costruzioni altrui, niente furti dalle casse degli altri.",
        "Niente client modificati per barare (fly, x-ray, kill aura...).",
        "Rispetto in chat. Chi non rispetta le regole perde l'accesso.",
        "Un account a testa: i nomi collegati al tuo account sono tuoi, non prestarli.",
    ],
    "privacy_h": "Privacy",
    "privacy": [
        "<strong>Account</strong>: dal login unico riceviamo un identificativo, la tua mail e il nome che hai messo nel "
        "profilo. La mail serve solo per avvisarti dell'approvazione e per la password di gioco.",
        "<strong>Nomi Minecraft</strong>: nome, tipo di account, stato, data; per gli offline la password di gioco "
        "solo cifrata (BCrypt), mai in chiaro: nessuno la può leggere, neanche Raoul.",
        "<strong>Richieste</strong>: il messaggio «chi sei?», la data e chi l'ha approvata.",
        "<strong>Server di gioco</strong>: chi è online e in che mondo; gli accessi rifiutati con il nome e un'impronta "
        "dell'indirizzo (non l'indirizzo), per 30 giorni.",
        "Il tuo indirizzo IP non viene salvato dal sito: resta in memoria al massimo un'ora per limitare gli abusi.",
        "Niente pubblicità, niente statistiche, un solo cookie tecnico per la sessione (e uno per la lingua). I dati "
        "restano sui computer di casa di Raoul.",
        "Vuoi vedere o cancellare i tuoi dati? Scrivi a Raoul.",
    ],
    "faq_h": "Domande frequenti",
    "faq": [
        ("Non vedo il link in chat.", "Apri la chat con <kbd>T</kbd>. Se non c'è, esci e rientra: il link vale 15 "
         "minuti e ne arriva uno nuovo a ogni ingresso."),
        ("Ho cliccato il link ma si apre sul computer sbagliato.", "Copialo e aprilo dove vuoi (anche dal telefono): "
         "vale finché non lo usi, al massimo 15 minuti."),
        ("Ho confermato ma sono uscito dal gioco prima dell'approvazione.", "Non si perde niente: la richiesta "
         "resta. Rientra quando è approvata: lo vedi in <em>I miei account Minecraft</em> su questo sito."),
        ("Originale o offline?", "Originale: hai comprato Minecraft e entri con l'account Microsoft, il server lo "
         "verifica da solo. Offline: usi un launcher senza account; il tuo nome lo protegge la password di gioco."),
        ("Ho dimenticato la password di gioco.", "Se sei entrato qui: <em>I miei account</em> &rsaquo; <em>Cambia la "
         "password di gioco</em>. Altrimenti scrivi a Raoul: ti manda un link per reimpostarla."),
        ("Mi dice «versione» o «incompatibile».", "Nel launcher scegli la versione scritta in cima alla pagina."),
        ("Il mondo non si sveglia.", "Aspetta nella lobby fino a un paio di minuti (di più la prima volta dopo una "
         "versione nuova). Poi riprova con <code>/server</code> e avvisa Raoul."),
        ("Ho già giocato qui prima.", "Il tuo nome è riservato: collegalo e un approvatore conferma che sei tu. "
         "Ritrovi mondi e inventario."),
        ("Posso avere più nomi?", "Sì: collega ogni nome dal gioco, uno alla volta."),
    ],

    "err_h": "Qualcosa non va",
    "err": {400: "Richiesta non valida.", 403: "Non puoi farlo da qui. Ricarica la pagina e riprova.",
            404: "Pagina non trovata.", 405: "Metodo non permesso.", 410: "Questo link non vale più.",
            413: "Troppi dati.", 429: "Troppe richieste da questo indirizzo: aspetta qualche minuto e riprova.",
            500: "Errore del server. Riprova tra poco.", 503: "Servizio non disponibile. Riprova tra poco."},
    "back_home": "Torna all'inizio",
    "pw_short": "La password deve avere almeno 8 caratteri.",
    "pw_long": "La password è troppo lunga.",
    "pw_space": "La password non può contenere spazi.",
    "pw_name": "La password non può essere il nome.",
    "pw_mismatch": "Le due password non coincidono.",
    "who_long": "Il messaggio è troppo lungo (al massimo 300 caratteri).",
    "name_invalid": "Il nome deve avere da 3 a 16 caratteri: lettere, numeri e trattino basso.",

    "mail_ok_subject": "Minecraft: {name} può entrare",
    "mail_ok": "Ciao,\n\nil nome {name} è stato approvato: puoi entrare in {address}.\n{offline}\nBuon divertimento!\n"
               "{base}\n",
    "mail_ok_offline": "Al primo ingresso scrivi /login <password di gioco>.\n",
    "mail_ko_subject": "Minecraft: richiesta per {name}",
    "mail_ko": "Ciao,\n\nla richiesta per il nome {name} non è stata accettata.\nSe pensi sia un errore, rispondi "
               "a Raoul.\n{base}\n",
    "mail_reset_subject": "Minecraft: nuova password di gioco per {name}",
    "mail_reset": "Ciao,\n\nRaoul ti manda un link per scegliere una nuova password di gioco per {name}:\n\n{link}\n\n"
                  "Vale 24 ore e una volta sola. Si apre il sito: entra con il tuo account e scegli la password.\n",

    "mail_req_subject": "Minecraft: {name} chiede di entrare",
    "mail_req": "{name} chiede di entrare nel Minecraft.\n\nNome: {name}, {kind}, {what}\nAccount: {who}\n"
                "Chi è: {message}\nAltri nomi: {others}\n\nApprova: {approve}\n\nRifiuta: {reject}\n\n"
                "I link sono solo tuoi e valgono 7 giorni: chiedono di entrare con il tuo account e una conferma.\n"
                "Decide il primo che risponde: gli altri ricevono una mail.\nTutte le richieste: {panel}\n",
    "mail_req_kind": {"premium": "originale (Microsoft)", "offline": "offline"},
    "mail_req_what": {"new": "nome nuovo", "claim": "rivendica un nome conosciuto"},
    "mail_req_none": "(nessuno)",
    "mail_req_noname": "(nessun nome nel profilo)",
    "mail_closed_subject": "Minecraft: {name} già {state} da {who}",
    "mail_closed": "La richiesta di {name} è già stata {state} da {who}: non serve fare altro.\n{panel}\n",
    "mail_invite_subject": "Minecraft: sei un approvatore",
    "mail_invite": "Ciao,\n\nRaoul ti ha aggiunto tra gli approvatori del suo Minecraft: quando qualcuno chiede di "
                   "entrare ti arriva una mail e puoi dire di sì o di no.\n\nEntra (o crea l'account) con questa mail "
                   "({email}):\n{link}\n\nVedrai solo le richieste e chi è online.\n",

    "a_panel": "Pannello",
    "a_nav": {"summary": "Riepilogo", "requests": "Richieste", "people": "Persone e nomi", "worlds": "Mondi",
              "online": "Online", "security": "Sicurezza", "log": "Registro", "approvers": "Approvatori"},
    "a_alarms": "Allarmi",
    "a_no_alarms": "Nessun allarme.",
    "a_alarm_never": "Il plugin non ha mai mandato lo stato.",
    "a_alarm_silent": "Il plugin non si fa sentire da più di 3 minuti.",
    "a_alarm_failed": "{n} comandi falliti nelle ultime 24 ore.",
    "a_alarm_stuck": "{n} comandi aspettano il plugin da più di 5 minuti.",
    "a_alarm_burst": "Raffica di accessi rifiutati: {n} in 10 minuti (per {by}).",
    "a_stat_pending": "richieste in attesa",
    "a_stat_online": "online",
    "a_stat_worlds": "mondi accesi",
    "a_stat_active": "nomi attivi ({n} persone)",
    "a_stat_reserved": "nomi riservati",
    "a_stat_refused": "accessi rifiutati (24 ore)",
    "a_worlds": "Mondi",
    "a_latest_events": "Ultimi eventi",
    "a_full_log": "Tutto il registro",
    "a_when": "Quando",
    "a_event": "Evento",
    "a_name": "Nome",
    "a_who": "Chi",
    "a_details": "Dettagli",
    "a_nothing": "Niente.",
    "a_pending": "In attesa ({n})",
    "a_no_pending": "Nessuna richiesta in attesa.",
    "a_account": "Account",
    "a_who_is": "Chi è",
    "a_no_message": "(nessun messaggio)",
    "a_other_names": "Altri nomi",
    "a_requested": "Richiesta",
    "a_none": "nessuno",
    "a_approve_x": "Approva {name}",
    "a_reject_x": "Rifiuta {name}",
    "a_closed_recently": "Chiuse di recente",
    "a_outcome": "Esito",
    "a_by": "Da",
    "a_online_now": {"one": "1 giocatore adesso.", "many": "{n} giocatori adesso."},
    "a_where": "Dove",
    "a_since": "Da quando",
    "a_actions": "Azioni",
    "a_waiting_or_lobby": "sala d'attesa o lobby",
    "a_kick_x": "Kick {name}",
    "a_ban_x": "Ban {name}",
    "a_ban_confirm": "Bannare {name}? Il nome viene sospeso.",
    "a_nobody_online": "Nessuno online.",
    "a_search_label": "Cerca per nome, mail o nome Minecraft",
    "a_search": "Cerca",
    "a_person": "Persona",
    "a_email": "Mail",
    "a_names": "Nomi",
    "a_last_login": "Ultimo accesso",
    "a_nobody": "Nessuno.",
    "a_unowned_h": "Nomi senza persona",
    "a_unowned_lead": "Riservati: nomi del giro che aspettano di essere rivendicati (chi ne collega uno fa una "
                      "rivendicazione che un approvatore conferma). «Libera» toglie la riserva.",
    "a_status": "Stato",
    "a_release_x": "Libera {name}",
    "a_release_confirm": "Liberare {name}? Chiunque potrà chiederlo.",
    "a_reserve_label": "Riserva nomi",
    "a_reserve_hint": "Uno per riga (o separati da spazi o virgole). I nomi che esistono già restano come sono "
                      "(un nome riservato non ancora rivendicato prende il tipo nuovo).",
    "a_reserve_premium": "Account originali (Microsoft)",
    "a_reserve_premium_hint": "Lascialo spento per i nomi offline: il server li tiene offline anche se un account "
                              "Microsoft ha lo stesso nome. Riserva a parte i nomi originali e quelli offline. "
                              "I nomi Bedrock iniziano con un punto (.Gamertag) e sono sempre account Xbox.",
    "a_reserve": "Riserva",
    "a_not_verified": "(non verificata)",
    "a_role": "Ruolo",
    "a_player": "giocatore",
    "a_created": "Creata",
    "a_language": "Lingua",
    "a_name_source": "Nome",
    "a_name_synced": "dal login, letto {when}",
    "a_refresh_name": "Rileggi adesso il nome dal login",
    "a_refresh_names": "Rileggi adesso tutti i nomi dal login",
    "a_refresh_names_hint": "I nomi seguono il login: si rileggono da soli ogni pochi minuti.",
    "a_note": "Chi è (nota)",
    "a_save": "Salva",
    "a_reset_box": "Link per la nuova password (vale 24 ore, una volta sola), mandato anche per mail se la persona "
                   "ha una mail:",
    "a_original": "Originale",
    "a_offline": "Offline",
    "a_operator": "operatore",
    "a_pw_set": "password impostata",
    "a_pw_none": "nessuna password",
    "a_suspend_x": "Sospendi {name}",
    "a_suspend_confirm": "Sospendere {name}? Viene anche buttato fuori.",
    "a_reactivate_x": "Riattiva {name}",
    "a_op_x": "Rendi operatore {name}",
    "a_deop_x": "Togli operatore a {name}",
    "a_op_confirm": "Cambiare operatore per {name}?",
    "a_reset_x": "Reimposta la password di {name}",
    "a_reset_confirm": "Creare un link per una nuova password di {name}?",
    "a_unlink_x": "Scollega {name}",
    "a_unlink_confirm": "Scollegare {name}? Torna riservato, la password si cancella.",
    "a_plays_as": "Gioca come <strong>{java}</strong> (Bedrock e Java sono un solo giocatore).",
    "a_also_bedrock": "Si gioca anche da Bedrock come <strong>{bedrock}</strong>.",
    "a_separate_x": "Separa {name} da {java}",
    "a_separate_confirm": "Separare {name} da {java}? Dal prossimo ingresso {name} torna un giocatore a sé.",
    "a_no_names": "Nessun nome.",
    "a_requests": "Richieste",
    "a_kind": "Tipo",
    "a_more": "Altro",
    "a_merge_with": "Unisci con un'altra persona",
    "a_merge_h": "Unisci {name}",
    "a_merge_lead": "I nomi e le richieste di <strong>{name}</strong> ({email}) passano all'altra persona; poi "
                    "<strong>{name}</strong> viene cancellata. L'account Zitadel non cambia.",
    "a_merge_names": "Nomi che passano: {names}.",
    "a_merge_into": "Unisci in",
    "a_next": "Avanti",
    "a_merge_confirm": "Confermi? <strong>{src}</strong> &rarr; <strong>{dst}</strong> ({email}). Non si torna "
                       "indietro.",
    "a_merge_do": "Unisci e cancella {name}",
    "a_cancel": "Annulla",
    "a_no_email": "senza mail",
    "a_worlds_lead": "I comandi vanno in coda per il plugin, che li esegue e risponde (sotto, «Ultimi comandi»).",
    "a_worlds_state": "Stato del {when}.",
    "a_worlds_stale": "Stato del {when}: vecchio, il plugin non si fa sentire.",
    "a_worlds_never": "Il plugin non ha ancora mandato lo stato.",
    "a_players": "{n} giocatori",
    "a_wake": "Sveglia",
    "a_sleep": "Dormi",
    "a_backup": "Backup ora",
    "a_sleep_confirm": "Ci sono {n} giocatori in {world}: farlo dormire? Tornano in lobby.",
    "a_latest_commands": "Ultimi comandi",
    "a_command": "Comando",
    "a_world": "Mondo",
    "a_result": "Esito",
    "a_security_lead": "Accessi rifiutati dal plugin (password sbagliata, nome non approvato, sospeso...). "
                       "L'indirizzo non si salva: «sorgente» è un'impronta, uguale per lo stesso indirizzo. Si "
                       "cancellano dopo 30 giorni.",
    "a_bursts_h": "Raffiche (ultima ora)",
    "a_bursts_lead": "Raffica: almeno {n} rifiuti in 10 minuti dalla stessa sorgente o per lo stesso nome. Avviso a "
                     "Home Assistant: {ha}, al massimo uno ogni 30 minuti.",
    "a_ha_on": "acceso",
    "a_ha_off": "spento (MC_HA_WEBHOOK_ID vuoto)",
    "a_no_bursts": "Nessuna raffica.",
    "a_ha_test": "Manda un avviso di prova a Home Assistant",
    "a_by_reason": "Per motivo (7 giorni)",
    "a_no_refusals": "Nessun rifiuto.",
    "a_latest_refusals": "Ultimi rifiuti",
    "a_reason": "Motivo",
    "a_source": "Sorgente",
    "a_count": "Quanti",
    "a_last": "Ultimo",
    "a_per": "Per",
    "a_log_filter_label": "Solo questo nome Minecraft",
    "a_filter": "Filtra",
    "a_approvers_lead": "Gli approvatori ricevono per mail ogni richiesta e la approvano o la rifiutano; vedono anche "
                        "chi è online, nient'altro. Decide il primo che risponde. Si aggiungono con la mail: ricevono "
                        "un invito a entrare (o a creare l'account) con quella mail e diventano approvatori al primo "
                        "accesso.",
    "a_invited": "invitato, non ancora entrato",
    "a_remove_x": "Togli {email}",
    "a_remove_confirm": "Togliere {email} dagli approvatori?",
    "a_new_approver": "Mail del nuovo approvatore",
    "a_add_invite": "Aggiungi e invita",
    "f_decided": "{name}: {state}.",
    "f_already": "{name}: già {state} da {who}.",
    "f_kicked": "{name}: buttato fuori.",
    "f_banned": "{name}: bannato (sospeso) e buttato fuori.",
    "f_invalid_names": "Nomi non validi, niente salvato: {names}",
    "f_reserved": "Riservati {added} nomi, {updated} aggiornati ({existing} c'erano già).",
    "f_note": "Nota salvata.",
    "f_synced": "Nomi letti dal login: {checked} persone, {changed} cambiati, {missing} non trovati.",
    "f_sync_changed": "Nome aggiornato dal login.",
    "f_sync_same": "Il nome è uguale a quello del login.",
    "f_sync_missing": "Questa persona non c'è più nel login (o non si può leggere): il nome resta com'è.",
    "f_sync_unavailable": "Il login non risponde: riprova tra qualche minuto.",
    "f_name_done": "{name}: fatto ({action}).",
    "f_merged": "Persone unite.",
    "f_world_cmd": "{world}: comando «{action}» in coda per il plugin.",
    "f_ha_sent": "Avviso di prova mandato a Home Assistant.",
    "f_ha_off": "Home Assistant non configurato (MC_HA_WEBHOOK_ID).",
    "f_bad_email": "Mail non valida.",
    "f_approver_exists": "C'è già un approvatore con questa mail.",
    "f_approver_added": "Approvatore aggiunto, invito mandato a {email}.",
    "f_approver_removed": "Approvatore tolto.",
}

# the console, versions and world settings pages keep their texts in their own files
from .console_texts import EN as _CONSOLE_EN, IT as _CONSOLE_IT  # noqa: E402
from .versions_texts import EN as _VERSIONS_EN, IT as _VERSIONS_IT  # noqa: E402
from .settings_texts import EN as _SETTINGS_EN, IT as _SETTINGS_IT  # noqa: E402

for _base, _extra in ((EN, _CONSOLE_EN), (IT, _CONSOLE_IT)):
    _base.update(_extra)
    _base["a_nav"] = dict(_base["a_nav"], console=_extra["c_nav"])
for _base, _extra in ((EN, _VERSIONS_EN), (IT, _VERSIONS_IT)):
    _base.update(_extra)
    _base["a_nav"] = dict(_base["a_nav"], versions=_extra["v_nav"])
for _base, _extra in ((EN, _SETTINGS_EN), (IT, _SETTINGS_IT)):
    _base.update(_extra)

TEXTS = {"en": EN, "it": IT}
assert EN.keys() == IT.keys(), sorted(EN.keys() ^ IT.keys())
