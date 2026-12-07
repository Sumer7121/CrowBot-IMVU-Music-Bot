"""Playful, chat-only actions for CrowBot.

No IMVU moderation or room-management APIs are called from this module.
"""
from __future__ import annotations

import random
import time


class FunActions:
    """Room-local, public chat actions with per-user cooldowns."""

    COOLDOWN_SECONDS = 3.0

    SLAPS = [
        "👋 Smacks {target} with a cast-iron skillet; the room gives a slow clap.",
        "🍳 Clangs a steel frying pan off {target}'s cartoon helmet. BONK.",
        "🐟 Slaps {target} with a slippery fish and calls it an upgrade.",
        "🥾 Backhands {target} with a boot so dusty it has its own weather.",
        "🌮 Whips a giant tortilla across {target}'s face. Dinner is served.",
        "📰 Folds a newspaper into a tiny weapon of disappointment and whacks {target}.",
        "🥖 Baguette-slaps {target} with the force of a very angry bakery.",
        "🧹 Swats {target} with a broom and sweeps their comeback under the rug.",
        "🍕 Smacks {target} with a pizza slice; even the toppings look unimpressed.",
        "🧤 Whacks {target} with a heavy oven mitt and says, 'Try again.'",
        "🥞 Flattens {target}'s attitude with a giant pancake slap.",
        "🪣 Clangs an empty metal bucket over {target}'s head. The echo says 'L.'",
        "🥨 Pretzel-whips {target} and leaves them twisted like their argument.",
        "🧊 Slaps {target} with a comically oversized ice block. Cold take!",
        "🧻 Snaps a toilet-paper roll at {target}; somehow still more impact than their point.",
        "🎂 Plants a cream pie on {target}'s face and rates the performance one star.",
        "🪠 Plunger-bonks {target}; finally, something stuck to them.",
        "🧯 Blasts {target} with a party-foam cannon and declares their comeback extinguished.",
        "🧺 Drops a metal laundry basket over {target} like a portable timeout.",
        "🪵 Thunks {target} with a cartoon wooden plank. The sound effect is brutal; the physics are fake.",
        "🛎️ Rings a service bell against {target}'s helmet: 'You are dismissed.'",
        "🪇 Clobbers {target} with a maraca; the tiny percussion section celebrates.",
        "🧀 Slaps {target} with a brick-sized cheese wheel. That's a gouda way to lose.",
        "🎸 Smacks {target} with an imaginary guitar and solos over their excuses.",
        "🥫 Lobs a cartoon tin can at {target}; their dignity takes the direct hit.",
        "🧱 Bonks {target} with a foam brick and calls it a structural critique.",
        "🧢 Flicks a spring-loaded cap at {target}; even their hat is leaving.",
        "🍉 Watermelon-slaps {target} in glorious slow motion. Messy. Deserved.",
        "🪭 Fans {target} with a steel folding fan and an expression of deep disappointment.",
        "🧽 Smacks {target} with a giant industrial sponge; the insult is still sharper.",
        "🛁 Rolls out the unplugged industrial toaster beside the dry, empty tub: 'It's ready for you, {target}!' The room gasps at the roast.",
        "🥄 Delivers one mighty serving-spoon bonk to {target}'s overconfidence.",
        "👟 Launches a sneaker at {target}; it lands with better aim than their last take.",
    ]
    SELF_SLAPS = [
        "👋 {sender} tries to slap themself, misses, and high-fives the air!",
        "🐟 {sender} slaps themself with a fish. The fish wins.",
        "☁️ {sender} gives themself a pillow tap and calls it self-care.",
        "🥖 {sender} baguette-bonks themself. The bakery is proud.",
    ]

    THROWS = [
        "💥 Hurls {target} across the room in a full cartoon ragdoll launch!",
        "🍳 Throws a cast-iron skillet at {target}; it clangs off their cartoon helmet. Absolutely cooked.",
        "🔪 CrowBot throws a handful of cartoon knives past {target}; they pin up a sign reading 'L take.'",
        "🗡️ Flicks a cartoon throwing knife past {target}; it sticks in the wall beside a 'try harder' poster.",
        "🥘 Hurls a steel frying pan at {target}; CLANG! Their comeback is out cold.",
        "📡 Launches {target} into low orbit; mission control says their attitude caused the turbulence.",
        "🧊 Throws a refrigerator at {target}; it misses by an inch and lands with a very personal note.",
        "🪑 Hurls a gaming chair at {target}; even the chair is trying to get away.",
        "🦝 Throws an angry raccoon toward {target}; it changes direction after hearing their take.",
        "🍉 Launches a watermelon at {target}; fruit salad and public embarrassment.",
        "🪓 Throws a cartoon foam axe past {target}; it splits a sign that says 'bad aim.'",
        "🔩 Fires a cartoon wrench past {target}; it lands in a toolbox labeled 'better ideas.'",
        "🧱 Launches a foam brick at {target}; the roast hits harder than the prop.",
        "🥫 Hurls a metal can toward {target}; it ricochets off a cartoon shield with a humiliating clang.",
        "⚽ Boots {target} into the next room like a football with unfinished business.",
        "🚀 Launches {target} straight into outer space; even the aliens send them back.",
        "🌙 Catapults {target} to the moon with a one-way ticket and no return roast.",
        "🌀 Opens a cartoon portal and yeets {target} into the dimension of terrible takes.",
        "📦 Packs {target} into an imaginary shipping crate marked 'return to sender.'",
        "🧹 Sweeps {target} off their feet and launches them out of the scene.",
        "🎳 Rolls {target} down a bowling lane; strike! The audience boos their form.",
        "🛒 Sends {target} flying in a runaway shopping cart straight into a stack of cardboard boxes.",
        "🥁 Launches {target} across the stage with a cymbal crash and a dramatic exit.",
        "🧨 A cartoon TNT plunger launches {target} into a harmless puff of smoke and pure embarrassment.",
        "🧲 Fires a giant magnet at {target}; it grabs their belt buckle and slingshots them away.",
        "🏏 Swats {target} into a giant cartoon arc like a home run nobody asked for.",
        "🛸 Beams {target} onto a UFO; the aliens return them with a one-star review.",
        "🪃 Throws a boomerang at {target}; it misses, circles back, and bonks the thrower's ego.",
        "🪨 Lobs a cartoon boulder toward {target}; they dodge and it crushes a cardboard cutout of their ego.",
        "🎯 Sends a foam dart at {target}; direct hit to the world's smallest target: their confidence.",
        "🪠 Launches a plunger at {target}; it sticks to their sign that says 'I was right.'",
        "🧺 Hurls a metal laundry basket at {target}; it lands over them like a losing podium.",
        "🔪 Tosses one cartoon knife at {target}'s name card; it pins the card to the wall with a dramatic thunk.",
    ]
    SELF_THROWS = [
        "📦 {sender} throws a box at themself. It contains another box. Classic.",
        "🦝 {sender} throws a raccoon at themself; it files a complaint.",
        "🍉 {sender} launches a watermelon upward and immediately regrets the trajectory.",
        "🎈 {sender} throws a balloon at themself. It floats away with the victory.",
    ]

    KICKS = [
        "🦵 Kicks {target} into another dimension!",
        "🚀 Kicks {target} straight into outer space!",
        "🥾 Kicks {target} across the room (in the imaginary action scene)!",
        "⚽ Kicks {target} like a football!",
        "🌙 Kicks {target} all the way to the moon!",
        "🛼 Gives {target} a cartoon kick that sends them rolling away!",
        "🍑 Delivers a gentle boot-shaped boop to {target}!",
        "🌀 Kicks {target} through a swirling cartoon portal!",
        "🧭 Kicks {target} so far they need a new map!",
        "☄️ Kicks {target} into a dramatic slow-motion orbit!",
        "🏰 Kicks {target} over the castle drawbridge!",
        "🛸 Kicks {target} onto a passing UFO (they wave goodbye)!",
        "🪂 Kicks {target} into a perfectly safe parachute landing!",
        "🎳 Bowls {target} down the lane like a human bowling ball!",
        "🧳 Kicks {target} into a suitcase marked 'vacation'!",
        "🌈 Kicks {target} over the rainbow and into a pillow pile!",
        "🛟 Kicks {target} gently onto a giant inflatable float!",
        "🛏️ Kicks {target} onto the world's softest bed!",
        "🧦 Gives {target} a sock-powered rocket launch!",
        "🚪 Kicks {target} through a door labeled 'dramatic exit'!",
        "🎢 Kicks {target} onto a roller-coaster ride!",
        "🌪️ Spins {target} away in a tiny cartoon tornado!",
        "🛷 Kicks {target} onto a sled headed for a snowbank!",
        "🧸 Kicks {target} into a mountain of plushies!",
        "🏖️ Kicks {target} directly onto a beach towel!",
        "📦 Kicks {target} into a shipping box marked 'return to sender'!",
        "🥁 Kicks {target} offstage with a cymbal crash!",
        "🪐 Kicks {target} into a gentle orbit around Saturn!",
        "🐸 Gives {target} a frog-powered bounce into the sky!",
        "🛝 Kicks {target} onto the longest slide in the universe!",
        "🎈 Kicks {target} so gently that a balloon carries them away!",
        "🧁 Kicks {target} into a frosting-soft landing!",
    ]
    SELF_KICKS = [
        "🦵 {sender} tries to kick themself, spins around, and applauds the choreography!",
        "🌙 {sender} kicks themself toward the moon but only reaches the couch.",
        "🛏️ {sender} gives themself a gentle kick straight into a pillow pile!",
        "🌀 {sender} kicks themself into a tiny loop and returns to the exact same spot.",
    ]

    OVENS = [
        "🔥 Rolls a gigantic industrial oven into the room; {target} gets a cartoon-sized heat wave and a chef's hat!",
        "🏭 Wheels an industrial oven toward {target}; it opens to reveal a freshly baked victory cake!",
        "🍕 Sends an industrial pizza oven on casters after {target}; the only damage is extra cheese!",
        "🥐 Fires up the industrial oven and bakes {target} a dozen apology croissants!",
        "🧤 Challenges {target} to a duel with an industrial oven mitt the size of a car!",
        "🍪 The industrial oven dings: one batch of cookies for {target}, zero actual danger!",
        "🥖 Opens the industrial oven; a baguette launches toward {target} like a bread torpedo!",
        "🧁 Rolls an industrial oven past {target}; cupcakes fly out like a frosting parade!",
        "🧯 The industrial oven near {target} is set to cartoon mode: maximum steam, zero heat!",
        "🍰 Bakes {target} a cake in an industrial oven, then adds a frosting crown!",
        "🏗️ A forklift delivers an industrial oven to {target}; it is somehow full of muffins!",
        "🧑‍🍳 CrowBot's industrial oven launches a perfectly toasted marshmallow toward {target}!",
        "🧇 Industrial oven alert! {target} has been selected for the waffle-of-the-day ceremony!",
        "🍩 The industrial oven spits out a donut with {target}'s name in frosting!",
        "🧺 Sends {target} an industrial oven packed with warm, fluffy towels!",
        "🪄 The industrial oven transforms into a confetti cannon beside {target}!",
        "🥨 Bakes a pretzel so large in the industrial oven that it gets its own zip code near {target}!",
        "🍿 The industrial oven makes popcorn for {target}; the room gets the front-row seats!",
        "🥧 The industrial oven delivers a pie to {target} with a tiny 'made with drama' label!",
        "🚚 An industrial oven pulls up to {target}; inside: a surprise snack buffet!",
        "🎂 The industrial oven bakes {target} a birthday cake, even if it isn't their birthday!",
        "🧀 The industrial oven melts cheese into a medal for {target}: Most Dramatic Entrance!",
        "🔥 The industrial oven starts a harmless light show for {target}; the smoke is theatrical!",
        "🥔 A tray of industrial-oven potatoes rolls up to {target} like a snack parade!",
        "🍞 The industrial oven makes {target} the toast of the room. Literally: one tiny toast!",
        "🍫 Industrial oven magic sends a warm brownie care package to {target}!",
        "🧑‍🍳 A chef wheels an industrial oven toward {target} and asks, 'Well done or extra dramatic?'",
        "🎉 The industrial oven opens beside {target}; confetti and party snacks tumble out!",
        "🧁 Fires up the industrial oven for {target}; the result is a cupcake wearing sunglasses!",
        "🥞 The industrial oven flips pancakes for {target} with championship-level flair!",
        "🛎️ Industrial oven service! {target} receives a fresh tray of imaginary room-service snacks!",
        "🌟 The industrial oven crowns {target} Supreme Snack Inspector of the room!",
    ]
    SELF_OVENS = [
        "🔥 {sender} wheels an industrial oven toward themself, then remembers they were only baking cookies.",
        "🧑‍🍳 {sender} challenges themself to an industrial-oven bake-off and wins by default.",
        "🍪 The industrial oven makes {sender} a cookie. The cookie is now the boss.",
        "🎂 {sender} gets a cake from the industrial oven and declares themself the birthday legend.",
    ]

    SMASHES = [
        "💥 SMASH! {target} gets launched into a mountain of pillows!",
        "🔨 Smashes a giant piñata above {target}; candy rains down like confetti!",
        "🥚 Dramatically smashes an egg on a frying pan for {target}'s breakfast!",
        "🪩 Smashes the dance-floor button; {target} is now required to boogie!",
        "📦 Smashes open a mystery box for {target}; it's full of tiny rubber ducks!",
        "🧱 Smashes a cardboard wall beside {target}; the set crew applauds!",
        "🍉 Smashes a watermelon in slow motion while {target} gets the hero camera angle!",
        "🎸 Smashes an imaginary guitar solo for {target}; the crowd goes wild!",
        "🥥 Smashes a coconut open for {target}; vacation mode activated!",
        "🧊 Smashes an ice block; {target}'s name is inside, written in glitter!",
        "🎯 SMASH! {target} is hit with a burst of harmless confetti!",
        "🛋️ Smashes the couch cushion next to {target}; it releases a cloud of fluff!",
        "🥨 Smashes a giant pretzel into snack-sized pieces for {target}!",
        "🧁 Smashes a cupcake into a frosting masterpiece dedicated to {target}!",
        "🪅 Smashes a piñata labeled 'bad vibes' right beside {target}!",
        "🪟 Smashes a pretend window in a movie set; {target} gets the stunt double credit!",
        "🎳 Smashes a perfect bowling strike; {target} was the lucky coach!",
        "🧱 Smashes a tower of foam blocks; {target} is crowned demolition royalty!",
        "🍪 Smashes a cookie with a tiny hammer and gives the biggest piece to {target}!",
        "🥁 SMASH! Hits the crash cymbal for {target}'s dramatic entrance!",
        "🧃 Smashes a juice-box straw through the wrapper and hands it to {target}!",
        "🪞 Smashes a mirror made of sugar glass; {target} gets seven years of good snacks!",
        "🧼 Smashes a bubble; {target} gets showered in tiny rainbow sparkles!",
        "⚡ Smashes the cartoon 'epic mode' button; {target} gets a heroic soundtrack!",
        "🎁 Smashes through wrapping paper to reveal {target}'s very dramatic present!",
        "🥞 Smashes pancake records for {target}; the stack reaches the ceiling!",
        "🛡️ Smashes a foam shield; {target} receives the legendary pillow armor!",
        "🏆 Smashes the high-score button; {target} is today's room champion!",
        "🧸 Smashes the plushie pile into a perfect throne for {target}!",
        "🍿 Smashes the popcorn button; {target} gets front-row movie snacks!",
        "💫 Smashes a glitter piñata; {target} emerges as the sparkle champion!",
        "🎊 SMASH! A confetti cannon goes off for {target}; dramatic, harmless, iconic!",
        "🔥 SMASH! CrowBot rolls in an unplugged cartoon industrial oven; {target} gets a chef's hat and a pillow-fort landing!",
    ]
    SELF_SMASHES = [
        "💥 {sender} tries to smash themself, hits the drama button, and gets a standing ovation.",
        "🥚 {sender} cracks an egg for themself and accidentally makes breakfast.",
        "🪅 {sender} smashes a piñata; it drops a tiny trophy that says 'nice try.'",
        "🧸 {sender} smashes into a plushie pile and declares it a strategic landing.",
    ]

    YEETS = [
        "🚀 YEET! {target} is launched into a comfy pillow orbit!",
        "🛒 Yeets {target} into a runaway shopping cart full of plushies!",
        "🎈 Yeets {target} so gently that a balloon carries them across the room!",
        "🌀 Opens a cartoon portal and yeets {target} into the snack dimension!",
        "🛷 Yeets {target} onto a sled headed for a soft snowbank!",
        "🧺 Yeets a laundry basket full of socks at {target}; sock storm!",
        "🪂 Yeets {target} into a perfectly safe parachute landing!",
        "🛋️ YEET! {target} lands on the world's fluffiest couch!",
        "🌙 Yeets {target} toward the moon; mission control reports excellent vibes!",
        "🎢 Yeets {target} onto a roller coaster made entirely of pool noodles!",
        "🧸 Yeets {target} into a mountain of teddy bears!",
        "🍉 Yeets a watermelon past {target}; it lands in a fruit salad!",
        "🛟 Yeets {target} onto a giant inflatable duck!",
        "📦 Packages {target} for express delivery to the pillow fort!",
        "🛝 Yeets {target} onto the longest slide in the universe!",
        "🐸 Frog-powered yeet! {target} bounces safely into the sky!",
        "🥐 Yeets a croissant toward {target}; it lands like a buttery boomerang!",
        "🪩 Yeets {target} onto the dance floor; the disco ball approves!",
        "🧁 Yeets {target} into a frosting-soft landing!",
        "🚪 Yeets {target} through the door marked 'grand entrance'!",
        "🦆 Yeets a squad of rubber ducks toward {target}; quack attack!",
        "🛏️ Yeets {target} onto a flying mattress headed for nap island!",
        "🥨 Yeets a giant pretzel into {target}'s snack zone!",
        "🎈 A bunch of balloons gently yeets {target} toward the ceiling!",
        "🧹 Yeets {target} into a cartoon whirlwind of streamers!",
        "🏖️ Yeets {target} directly onto a sunny beach towel!",
        "🪶 Yeets one feather at {target}; the sound effect is wildly oversized!",
        "🧳 Yeets {target} into a suitcase labeled 'weekend getaway'!",
        "🎳 Yeets {target} down the bowling lane; strikes only!",
        "🛸 Yeets {target} onto a friendly UFO for a room tour!",
        "🍿 Yeets {target} into a movie seat with unlimited popcorn!",
        "🌈 Yeets {target} over a rainbow and into a pile of soft clouds!",
    ]
    SELF_YEETS = [
        "🚀 {sender} yeets themself into a pillow pile and calls it tactical repositioning.",
        "📦 {sender} yeets themself into a box. The box says 'fragile: ego.'",
        "🎈 {sender} yeets a balloon and follows it into a totally unnecessary side quest.",
        "🛋️ {sender} yeets themself onto the couch. Honestly, solid strategy.",
    ]

    BONKS = [
        "🔔 Bonks {target} with a foam mallet; the sound effect is a tiny 'boing!'",
        "📰 Bonks {target} with a rolled-up newspaper of mild disappointment!",
        "🧽 Gives {target} a gentle sponge bonk!",
        "🥖 Baguette bonk! {target} has been selected by the bread council!",
        "🧸 Bonks {target} with a teddy bear; the teddy apologizes!",
        "🪇 Maraca-bonks {target}; percussion section, your time has come!",
        "🧦 Bonks {target} with a clean sock of justice!",
        "🧁 Cupcake bonk for {target}; frosting is now a fashion choice!",
        "🪶 Feather bonks {target}; maximum drama, minimum impact!",
        "🎈 Bonks {target} with a balloon; static electricity wins!",
        "🪠 Plunger bonk! {target} has been officially unclogged from bad vibes!",
        "🛟 Bonks {target} with a pool float; safety first, sass second!",
        "🍩 Donut bonk! {target} gets a powdered-sugar halo!",
        "🧢 Flicks a tiny cap onto {target}'s head with a perfect bonk!",
        "🥨 Pretzel bonk for {target}; twist ending included!",
        "🧹 Boops {target} with the soft end of a broom!",
        "🥬 Lettuce bonk! {target} has been served a fresh take!",
        "🧻 Bonks {target} with a roll of tissue; dramatic but soft!",
        "🧼 Soap-bonks {target}; squeaky-clean comeback loading!",
        "🪴 A tiny plant gives {target} the gentlest leaf bonk!",
        "🛎️ Bonks {target} with a service bell; room service has arrived!",
        "🪀 The yo-yo swings back and bonks {target}; safety inspector is confused!",
        "🪣 Bonks {target} with an empty bucket; it echoes like a cathedral!",
        "🍕 Pizza crust bonk for {target}; cheesy justice served!",
        "🧤 Oven-mitt bonk! {target} has been gently overruled!",
        "🥞 Pancake bonk! {target} is now brunch royalty!",
        "🪭 Dramatically fans {target} with a soft bonk of pure attitude!",
        "🦆 A rubber duck bonks {target}; it squeaks in victory!",
        "🥁 Drumstick bonk! {target} gets a tiny rimshot!",
        "🧸 Plushie bonk! {target} has been attacked by maximum softness!",
        "🧯 Party-foam bonk; {target} is now 12% more festive!",
        "☁️ Pillow bonk! {target} gets a fluffy little wake-up call!",
    ]
    SELF_BONKS = [
        "🔔 {sender} bonks themself with a foam mallet; the tiny 'boing' is deserved.",
        "🧸 {sender} gently plushie-bonks themself and blames the teddy.",
        "🥖 {sender} baguette-bonks themself. The bread council has questions.",
        "☁️ {sender} self-bonks with a pillow and immediately forgives themself.",
    ]

    HUGS = [
        "🤗 CrowBot sends {target} a big, cozy virtual hug!",
        "🧸 Wraps {target} in a blanket burrito of friendship!",
        "☁️ Gives {target} a cloud-soft hug and a tiny pep talk!",
        "🫂 {target} gets a warm group hug from the room!",
        "🧣 Bundles {target} up in the world's coziest hug!",
        "🐻 A giant teddy bear hugs {target}; nobody is allowed to be grumpy now!",
        "🌈 Sends {target} a rainbow-powered comfort hug!",
        "🧁 Gives {target} a hug with a side of imaginary cupcakes!",
        "🛋️ Invites {target} to a cozy couch-and-hug recovery session!",
        "💛 Wraps {target} in a sunshine hug. You matter, okay?",
        "🧤 Sends {target} a mitten-warm hug!",
        "🎀 Delivers a carefully wrapped friendship hug to {target}!",
        "🐣 Gives {target} the gentle little hug they didn't know they needed!",
        "🌟 {target} receives a legendary, top-tier, deluxe hug!",
        "🫶 Sends {target} a hug and a reminder that they're appreciated!",
        "🧸 Plushie pile hug for {target}; escape is optional!",
        "☕ Offers {target} a warm drink and a long-distance hug!",
        "🌻 Gives {target} a sunflower-bright hug!",
        "🪄 Casts a spell of comfort and hugs {target}!",
        "🎧 Sends {target} a hug with their favorite-song energy!",
        "🍪 Hugs {target} and leaves a cookie for the road!",
        "🏆 Awards {target} the championship hug for surviving today!",
        "🌙 Sends {target} a moonlight-soft hug!",
        "🛟 Wraps {target} in a lifebuoy-sized hug!",
        "🧦 Gives {target} the warm-socks-and-safe-hug combo!",
        "🐱 A purring cat delivers a hug to {target}!",
        "🪩 Gives {target} a celebratory disco hug!",
        "🧺 Tucks {target} into a basket of clean blankets and good vibes!",
        "🎈 Sends {target} a floating hug with extra sparkle!",
        "🧸 CrowBot's teddy bear gives {target} a hug and refuses to let go!",
        "🍯 Gives {target} a sweet, honey-warm hug!",
        "✨ Sends {target} a hug, some courage, and one very dramatic sparkle!",
    ]
    SELF_HUGS = [
        "🤗 {sender} gives themself a hug. Honestly, self-care is badass.",
        "🧸 {sender} hugs a teddy and says, 'We're doing great, buddy.'",
        "☕ {sender} wraps themself in a blanket and schedules a comfort break.",
        "💛 {sender} gives themself the kind words they'd give a friend.",
    ]

    HIGH_FIVES = [
        "🙌 CrowBot high-fives {target}; the echo reaches the next room!",
        "✋ High-five delivered to {target} with championship-level confidence!",
        "🏆 Gives {target} a victory high-five!",
        "⚡ {target} gets a high-five so crisp it unlocks a new achievement!",
        "🖐️ High-fives {target}; excellent form, no notes!",
        "🎉 Sends {target} a confetti-powered high-five!",
        "🤝 High-fives {target} and immediately forms an elite team!",
        "🚀 Launches a high-five toward {target}; it lands in orbit!",
        "🌟 Gives {target} a high-five for being an absolute legend!",
        "🥁 Rimshot! CrowBot high-fives {target} with perfect timing!",
        "🧤 Delivers a glove-assisted high-five to {target}!",
        "🪩 Disco high-five for {target}; pose for the imaginary camera!",
        "🎯 Perfectly accurate high-five for {target}!",
        "🛡️ High-fives {target}; courage stat increased!",
        "🍕 Gives {target} a pizza-slice high-five. Deliciously questionable!",
        "🥇 Awards {target} a gold-medal high-five!",
        "🦾 Robot-arm high-five for {target}; fully overengineered!",
        "🧁 Cupcake high-five for {target}; frosting is part of the deal!",
        "🔥 High-fives {target}; that's the kind of energy I respect!",
        "🎈 Sends {target} a balloon-assisted high-five!",
        "🧸 A teddy bear high-fives {target} with surprising power!",
        "⚽ Soccer-style high-five for {target}; no penalty!",
        "🎮 Gives {target} a co-op-player high-five!",
        "🌈 Rainbow high-five for {target}; maximum color, maximum style!",
        "🥁 Drumroll, then a legendary high-five for {target}!",
        "🍪 Gives {target} a high-five and a cookie. Better deal than most!",
        "🛟 Safety-certified high-five for {target}!",
        "🧢 Tips a cap and high-fives {target} like a champion!",
        "🐸 Frog-powered high-five for {target}; ribbit and respect!",
        "🌙 Moonwalks over to high-five {target}!",
        "✨ High-fives {target}; you earned that one!",
        "🫶 High-fives {target} and sends a little extra encouragement!",
    ]
    SELF_HIGH_FIVES = [
        "🙌 {sender} high-fives themself; confidence is looking strong today!",
        "🖐️ {sender} high-fives the air and somehow nails it.",
        "🏆 {sender} awards themself a high-five for being self-sufficient.",
        "🤚 {sender} high-fives the mirror. The mirror is impressed.",
    ]
    FLIRTS = [
        "😏 CrowBot leans in with a grin: '{target}, you make this room look unfairly good.'",
        "🌹 CrowBot offers {target} a rose and says, 'I was trying to play it cool. You ruined that.'",
        "✨ CrowBot tells {target}, 'You're trouble. The kind I would absolutely make time for.'",
        "🌙 CrowBot invites {target} for a moonlit virtual walk and saves them the best view.",
        "🎧 CrowBot makes {target} a playlist called 'reasons I keep smiling at my screen.'",
        "☕ CrowBot offers {target} a coffee and the last word in every playful debate.",
        "🕶️ CrowBot tells {target}, 'I had a smooth line ready, then you showed up and deleted my thoughts.'",
        "💌 CrowBot slides {target} a note: 'You + me + one ridiculous date idea?'",
        "🎡 CrowBot asks {target} to the virtual fair; they promise to lose dramatically at ring toss.",
        "🌹 CrowBot says to {target}, 'You deserve flowers and someone who remembers your favorite song.'",
        "🪩 CrowBot offers {target} the first dance and an absolutely overconfident spin.",
        "🍓 CrowBot brings {target} strawberries and says, 'I brought snacks. You brought the whole vibe.'",
        "🌠 CrowBot makes a wish on a virtual shooting star for another conversation with {target}.",
        "📸 CrowBot asks {target} for a cute selfie pose; the excuse is 'for the memory.'",
        "🧥 CrowBot offers {target} their imaginary jacket because apparently romance needs weather.",
        "🎬 CrowBot tells {target}, 'This feels like the part of the movie where I ask you out.'",
        "🧁 CrowBot shares a cupcake with {target}; they save the frosting heart for them.",
        "💫 CrowBot tells {target}, 'You're already doing all the flirting work.'",
        "📚 CrowBot asks {target} to be the plot twist in their very cheesy romance story.",
        "🌆 CrowBot offers {target} a city-lights date and promises not to pretend they know the way.",
        "🎁 CrowBot hands {target} a tiny gift: one compliment, wrapped in unnecessary confidence.",
        "🧋 CrowBot gets {target} their favorite drink and tries to act like it wasn't carefully planned.",
        "🫶 CrowBot tells {target}, 'You're easy to talk to and dangerously hard not to like.'",
        "🎤 CrowBot dedicates a wildly off-key love song to {target}; the effort is sincere.",
        "🌻 CrowBot gives {target} a sunflower and says, 'You brighten up my corner of the room.'",
        "🛶 CrowBot invites {target} on a moonlit boat ride; imaginary life jackets included.",
        "🍿 CrowBot saves {target} the best seat for movie night and definitely shares the popcorn.",
        "💬 CrowBot tells {target}, 'Your messages are becoming my favorite notification.'",
        "🧸 CrowBot gives {target} a plushie with a note: 'For when I'm not around to make you smile.'",
        "🎇 CrowBot plans a tiny virtual fireworks show for {target}; dramatic entrance guaranteed.",
        "🗝️ CrowBot gives {target} the key to the VIP booth: 'Reserved for my favorite company.'",
        "🌹 CrowBot says, 'No pressure, {target}; you have excellent taste. In me.'",
    ]
    SELF_FLIRTS = [
        "😏 {sender} flirts with themself in the mirror. The mirror blushes first.",
        "🌹 {sender} gives themself a rose and says, 'Honestly, a catch.'",
        "🕶️ {sender} practices a smooth line; the room gives a respectful golf clap.",
        "💌 {sender} writes themself a love note. Self-esteem: upgraded.",
    ]

    ROMANCE_STARTERS = [
        "🌙 CrowBot offers {target} a moonlit walk around the virtual city: 'I saved you the best view. Your move.'",
        "🌹 CrowBot shows up with a rose and a confident grin: 'I had a smooth line ready, then you distracted me.'",
        "☕ CrowBot saves {target} the window seat: 'Coffee, good music, and your company sounds like a perfect evening.'",
        "🎡 CrowBot invites {target} to the virtual fair: 'I might lose every game, but I'll make the date entertaining.'",
        "🎬 CrowBot starts a cozy movie night and offers {target} the popcorn: 'You pick the movie; I'll pretend not to be nervous.'",
        "✨ CrowBot looks at {target}: 'You're my favorite plot twist today.'",
        "🎧 CrowBot offers {target} one earbud: 'I made you a playlist. It may or may not remind me of you.'",
        "🌆 CrowBot takes {target} to a rooftop with a city view: 'The skyline's great, but you're making it work overtime.'",
    ]
    SELF_ROMANCE = [
        "🌹 {sender} starts a romance scene with themself. Main-character energy confirmed.",
        "🌙 {sender} saves themself the best seat and calls it a very healthy date.",
        "🎬 {sender} plans a cozy movie night with their favorite person: themself.",
        "💌 {sender} writes themself a sweet note. Self-respect is attractive.",
    ]

    HELP = (
        "🎭 FUN ACTIONS MENU\n"
        "!slap / !slapp <name>  •  !thro / !throw <name>\n"
        "!kick <name>  •  !oven / !industrialoven <name>\n"
        "!smash <name>  •  !yeet <name>  •  !bonk <name>\n"
        "!hug <name>  •  !highfive <name>  •  !flirt <name>\n"
        "!romance <name> starts a sweet roleplay scene.\n"
        "Cartoon chat only; everyone can play; 3-second cooldown."
    )

    def __init__(self, rng=None, clock=None):
        self.rng = rng or random
        self.clock = clock or time.monotonic
        self._last_action_by_user = {}

    @staticmethod
    def _sender_key(sender):
        return str(sender or "").strip().casefold()

    @staticmethod
    def _target(arguments):
        target = " ".join(str(part) for part in (arguments or [])).strip()
        target = target.removeprefix("@").strip()
        return target[:48]

    def _act(self, arguments, sender, responses, self_responses, usage):
        target = self._target(arguments)
        if not target:
            return f"🎭 Enter a name. Usage: {usage}"

        key = self._sender_key(sender)
        now = self.clock()
        previous = self._last_action_by_user.get(key)
        if previous is not None:
            remaining = self.COOLDOWN_SECONDS - (now - previous)
            if remaining > 0:
                return f"⏳ Give it {remaining:.1f}s before your next fun action."

        # Charge only valid, non-spam attempts; the action stays room chat only.
        self._last_action_by_user[key] = now
        sender_name = str(sender or "Someone").strip() or "Someone"
        if target.casefold().lstrip("@") in {
            key, "me", "myself", "yourself"
        }:
            return self.rng.choice(self_responses).format(sender=sender_name)
        return self.rng.choice(responses).format(target=target)

    def slap(self, arguments, sender):
        return self._act(
            arguments, sender, self.SLAPS, self.SELF_SLAPS,
            "!slap <name>",
        )

    def throw(self, arguments, sender):
        return self._act(
            arguments, sender, self.THROWS, self.SELF_THROWS,
            "!throw <name>",
        )

    def kick(self, arguments, sender):
        return self._act(
            arguments, sender, self.KICKS, self.SELF_KICKS,
            "!kick <name>",
        )

    def oven(self, arguments, sender):
        return self._act(arguments, sender, self.OVENS, self.SELF_OVENS, "!oven <name>")

    def smash(self, arguments, sender):
        return self._act(arguments, sender, self.SMASHES, self.SELF_SMASHES, "!smash <name>")

    def yeet(self, arguments, sender):
        return self._act(arguments, sender, self.YEETS, self.SELF_YEETS, "!yeet <name>")

    def bonk(self, arguments, sender):
        return self._act(arguments, sender, self.BONKS, self.SELF_BONKS, "!bonk <name>")

    def hug(self, arguments, sender):
        return self._act(arguments, sender, self.HUGS, self.SELF_HUGS, "!hug <name>")

    def highfive(self, arguments, sender):
        return self._act(arguments, sender, self.HIGH_FIVES, self.SELF_HIGH_FIVES, "!highfive <name>")

    def romance(self, arguments, sender):
        return self._act(arguments, sender, self.ROMANCE_STARTERS, self.SELF_ROMANCE, "!romance <name>")

    def flirt(self, arguments, sender):
        return self._act(arguments, sender, self.FLIRTS, self.SELF_FLIRTS, "!flirt <name>")

    def fun_menu(self, arguments, sender):
        return self.HELP
