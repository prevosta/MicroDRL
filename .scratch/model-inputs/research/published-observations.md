# What published StarCraft II micro agents observe

Read 2026-12-24 from papers and source code. Code links are pinned to the commit read. "Inference" marks our own reasoning; everything else is what the source shows.

## Takeaways

1. **The common core is small.** SMAC gives, per enemy: whether it can be attacked, distance, relative x and y, health, shield and type label. No velocity, facing, enemy cooldown or time since last hit. [SMAC code][smac-obs]
2. **Scaling is by fixed maxima**: positions by sight range, health and shield by the unit's own maximum. Our `health / 100` instead gives absolute health. No source compares the two.
3. **Type is normally a one-hot label.** No source found gives speed, range or damage as inputs, or compares label with stats.
4. **Enemy count is normally handled with one fixed slot per enemy, zeros when absent.** Slots keep the same enemy for the whole fight; they are not sorted by distance. No source found compares sorted with unsorted slots.
5. **Direct evidence on single inputs is thin.** The best is SMACv2: enemy health is the most important individual feature. No ablation was found for own cooldown, own order, facing, velocity, time since last hit or grenades. Our ablations would have to settle those.
6. **Memory mattered for kiting in SMAC**, where the unit cannot see its own cooldown. The authors do not say what the memory was used for.
7. **Live grenades have one precedent**: AlphaStar Unplugged's code lists the KD8 charge as an ordinary unit type in its entity list. No micro benchmark read here includes it.

## What each source gives the unit

| Source | About itself | About each enemy | Terrain |
|---|---|---|---|
| SMAC, defaults ([code][smac-obs]) | health, shield, type; which moves are legal. **Not its cooldown or position** | attackable, distance, dx, dy, health, shield, type | off by default: walkability at 8 points, height at 9 |
| SMACv2 ([code][smac2-obs], [config][smac2-cfg]) | as SMAC, plus x and y divided by map size | as SMAC | same options, off in the config read |
| SMAX, a JAX imitation of SMAC ([code][smax-obs]) | health, x, y, **cooldown**, type | health, dx, dy, **last movement, last target, cooldown**, type | none |
| Usunier 2016, Brood War ([section 5.1][usunier]) | type, position, health, shield, **cooldown, current command and its target position** | the same, enemies included | none listed |
| MazeBase, Brood War kiting ([paper][mazebase]) | health, **cooldown**, x, y | health, cooldown, x and y are the features listed for units | none listed |
| Shao 2018, Brood War ([paper][shao]) | health, **cooldown**, last action | no slots: 8 sectors, each with the sum and maximum of a closeness value | closeness of obstacles in the same 8 sectors |
| MicroStar, StarCraft II thesis ([paper][microstar]) | type, position, health, shield, energy, **cooldown** | same 54-number vector | minimap with height and walkability |
| AlphaStar Unplugged, full game ([code][as-units]) | type, attributes, position, health, shield, **cooldown, orders**, buffs, more | same vector; fields the game hides are empty | not examined |

Notes on SMAC:

- Own cooldown exists only in the global state used in training, [divided by a per-type maximum][smac-state]. The acting unit never sees it.
- The unit's last action is not in the environment's default observation, but [PyMARL's default config][pymarl-cfg] adds it as a one-hot, along with a recurrent network. So the published SMAC agents do have memory.
- The paper [describes][smac] the last actions of allies, height and walkability as observations, but its appendix C.2 says its experiments left all three out.

## Scaling

- **SMAC:** offsets and distance divided by sight range (fixed at 9); health and shield divided by the unit's maximum. [Code][smac-obs]. The paper says all features are "normalised by their maximum values". [Paper][smac]
- **SMAX:** offsets divided by the observer's own sight range; cooldown divided by the type's cooldown and clipped to 0-1. [Code][smax-obs]
- **Shao:** real values divided by their maximum; closeness falls linearly from 1 to 0.05 at sight range. [Paper][shao]
- **AlphaStar Unplugged:** mostly one-hot buckets rather than plain numbers: square root of health, cooldown capped at 32, binary-coded position; health is also given as a ratio. So it carries both absolute and relative health. [Code][as-units]
- No source read here ablates input scaling. MAPPO's ["value normalization"][mappo] result concerns the training targets, not the inputs.

## By decision

### Enemy slots

- **Count:** SMAC allots one slot per enemy in the scenario, which its paper takes [up to 64 Zerglings][smac]. An enemy that is dead or out of sight becomes zeros. [Code][smac-obs]
- **Order:** the slot is the enemy's fixed index, and "attack enemy k" refers to the same k. [Code][smac-obs]. Order is thus tied to the action.
- **Alternatives to slots:**
  - Sectors with sums and maxima (Shao) make the input independent of unit count. Shao calls it efficient but reports no ablation of it. [Paper][shao]
  - SMAX has an optional sector mode with a fixed number of unit slots per sector. [Code][smax-obs]
  - Entity lists: AlphaStar Unplugged takes [up to 512 entities and truncates the rest][asu]; MicroStar pads and masks to a maximum. [Paper][microstar]
- **Evidence** ([Hao et al.][hpn], several SMAC maps):
  - Order-independent designs that keep the link between enemy k and "attack k" beat plain QMIX.
  - Simple pooling with a shared embedding (Deep Set) did **worse** than plain QMIX, "especially in 3s5z_vs_3s6z and 6h_vs_8z".
  - Shuffling slots as data augmentation was unstable and collapsed on all but one map.
- [S2RL][s2rl] argues that attending to only the few relevant entities helps, and reports gains from sparse attention used as a training aid. That is not a test of a hard cut-off.
- **Silent:** nearest-first ordering, how many slots suffice, and a "nearest k plus summary of the rest" design.
- *Inference:* our attack action always targets `enemies[0]`, so sorted slots keep the slot-to-action link that Hao et al. found valuable. The Deep Set result warns against replacing slots with a pooled summary; it says nothing against adding one.

### Enemy type: label or stats

- One-hot label: SMAC, SMACv2, SMAX, Usunier, MicroStar (links in the table). SMAC omits it when a map has a single type. [Code][smac-obs]
- SMAC's label is defined per scenario, and its own code comments warn that the same type can get different bits for allies and enemies. [Code][smac-type]
- AlphaStar Unplugged adds a table of yes/no unit attributes (for example "Summoned") to the label, [but not speed, range or damage][as-data].
- **Evidence:** SMACv2 found unit variety "significantly impacts the difficulty" and that melee-only fights were easier than ranged ones. True attack and sight ranges added only a small effect. [Paper, appendix, figure 12][smac2]. This varies the fights, not the inputs.
- SMACv2 did **not** test hiding type: its masks (table 1) cover health, shield, x, y, distance and ally actions only. [Paper][smac2]
- **Silent:** label versus stats.
- *Inference:* a label cannot say anything about a type never seen in training; stats might.

### Own state: current order and facing

- **Cooldown** is given by every source in the table except SMAC and SMACv2. MazeBase describes its kiting task as fleeing, then shooting "when its weapon has cooled down". [Paper][mazebase]. No ablation was found.
- **Current order:** given by Usunier (command type and target position) and AlphaStar Unplugged. PyMARL and Shao give the last action instead. Shao says the last action "has been proven to be helpful", citing other work rather than testing it. [Paper][shao]
- COMA's StarCraft paper says outright that it does "not include any information about the units' current target". [Paper][coma]
- **Facing:** absent from every micro source read. PySC2 [exposes it][pysc2], yet AlphaStar Unplugged's [unit encoder][as-units] does not use it.
- **Position:** SMACv2's config turns own position on; the paper gives no ablation of it.

### Remembered numbers

- **Velocity:** no source gives a measured velocity. Nearest are SMAX's last movement of each unit, and Shao's copy of the whole previous step's state, from which motion could be derived. [SMAX code][smax-obs], [Shao][shao]
- **Time since last hit:** absent from every source.
- **Memory in general:**
  - SMACv2: removing recurrence gave "a significant decrease in performance", though the memoryless network still learned reasonable policies. [Paper, figure 12d][smac2]
  - SMAC: on the kiting map 3s_vs_5z (3 Stalkers against 5 Zealots) a recurrent layer was "crucial to being able to learn how to kite effectively"; on the easy 3s5z it was not needed. [Paper, section 6 and figure 8][smac]
  - AlphaStar Unplugged: no memory beat an LSTM for imitation learning, in the full game. [Section 5.6][asu]
- *Inference:* SMAC agents cannot see their own cooldown, so their memory may mainly be replacing it. We already give cooldown, so the kiting result does not show that we need more memory. It does suggest that attack timing is essential to kiting.
- Enemy cooldown, orders and engaged target are listed as ["Not populated for enemies"][proto] in Blizzard's protocol. This matches our measurements in [facts.md](../facts.md). SMAX can show them only because it is its own simulator.

### Live grenades

- The KD8 charge is unit type 830 in [PySC2][pysc2-units] and appears as `Terran.KD8Charge`, attribute "Summoned", in [AlphaStar Unplugged's unit table][as-data]. It would therefore enter as one more entity with a type and position.
- Other area effects (storms and the like) are a separate list in the protocol, with [id, positions, owner and radius][proto]. AlphaStar Unplugged's config [adds effects to the unit list][as-cfg].
- **Silent:** time to explosion, any grenade-specific input, and whether seeing it helps. SMAC, SMACv2 and SMAX have no Reapers.

## Which inputs were shown to matter

- **SMACv2 masking study** ([paper][smac2], sections 5.2 and 7.3). A network predicts a trained agent's values with some inputs hidden.
  - "Enemy health is the most important individual feature", throughout the fight, in all SMACv2 scenarios tested, with similar patterns in SMAC.
  - Hiding all enemy or all ally features also matters in SMACv2.
  - It measures how well values can be predicted, not win rate after retraining without the input.
- **SMAC can be won nearly blind.** On several maps a policy seeing only the timestep and agent number matched the full one; on SMACv2, with random teams and positions, it failed. [Paper][smac2]
- *Inference:* our ablations need random starts and enemies, or useful inputs may look useless.
- **MAPPO** found that what the critic sees matters, and that redundant inputs can hurt it. [Section 5.2][mappo]. This concerns a training-only critic.

## Limits

- The AlphaStar findings come from the open-source AlphaStar Unplugged code and paper; the original Nature supplement was not read.
- SMACv2's per-feature results are plots. Only the authors' written conclusions are reported here.
- "No source" means none of those read here, plus a handful of web searches; it is not a systematic review.
- MazeBase, Usunier and Shao used the older Brood War, whose interface exposes more about enemies.

[smac]: https://arxiv.org/pdf/1902.04043
[smac-obs]: https://github.com/oxwhirl/smac/blob/d6aab33f76abc3849c50463a8592a84f59a5ef84/smac/env/starcraft2/starcraft2.py#L946-L1125
[smac-state]: https://github.com/oxwhirl/smac/blob/d6aab33f76abc3849c50463a8592a84f59a5ef84/smac/env/starcraft2/starcraft2.py#L1172-L1258
[smac-type]: https://github.com/oxwhirl/smac/blob/d6aab33f76abc3849c50463a8592a84f59a5ef84/smac/env/starcraft2/starcraft2.py#L1385-L1422
[smac2]: https://arxiv.org/pdf/2212.07489
[smac2-obs]: https://github.com/oxwhirl/smacv2/blob/577ab5a2cff2391f8df582da5731ea9cd6adf3c6/smacv2/env/starcraft2/starcraft2.py#L1464-L1720
[smac2-cfg]: https://github.com/oxwhirl/smacv2/blob/577ab5a2cff2391f8df582da5731ea9cd6adf3c6/smacv2/examples/configs/sc2_gen_protoss.yaml
[smax-obs]: https://github.com/FLAIROx/JaxMARL/blob/3f4f3d3fc5de08cf179b6dae7db68d40abe85b5f/jaxmarl/environments/smax/smax_env.py#L813-L980
[pymarl-cfg]: https://github.com/oxwhirl/pymarl/blob/c971afdceb34635d31b778021b0ef90d7af51e86/src/config/default.yaml#L40-L43
[usunier]: https://arxiv.org/pdf/1609.02993
[mazebase]: https://arxiv.org/pdf/1511.07401
[shao]: https://arxiv.org/pdf/1804.00810
[microstar]: https://theses.liacs.nl/pdf/2022-2023-PrinsJelmer.pdf
[coma]: https://arxiv.org/pdf/1705.08926
[hpn]: https://arxiv.org/pdf/2203.05285
[s2rl]: https://arxiv.org/pdf/2206.11054
[mappo]: https://arxiv.org/pdf/2103.01955
[asu]: https://arxiv.org/pdf/2308.03526
[as-units]: https://github.com/google-deepmind/alphastar/blob/700b1e74364ed5dfc66f6cd2574c5ffac2fa474e/alphastar/architectures/components/units.py#L181-L275
[as-data]: https://github.com/google-deepmind/alphastar/blob/700b1e74364ed5dfc66f6cd2574c5ffac2fa474e/alphastar/architectures/components/static_data/unit_encoder_data.py#L719
[as-cfg]: https://github.com/google-deepmind/alphastar/blob/700b1e74364ed5dfc66f6cd2574c5ffac2fa474e/alphastar/unplugged/configs/alphastar_supervised.py#L70
[pysc2]: https://github.com/google-deepmind/pysc2/blob/0df53d38c153972f1e368572ba65b1442a0fd41f/pysc2/lib/features.py#L166-L213
[pysc2-units]: https://github.com/google-deepmind/pysc2/blob/0df53d38c153972f1e368572ba65b1442a0fd41f/pysc2/lib/units.py#L177
[proto]: https://github.com/Blizzard/s2client-proto/blob/880dc6953dc2481afc874d3fed62be42c4621f7a/s2clientprotocol/raw.proto
