| file-param | for |
| --- | --- |
| aircraft | Mi-24P |
| petrovich-role | copilot |
| run-on-trigger | controls-to-player |
| step-delay-s | 0 |

| condition | effector | value | petrovich-says | comment |
| --- | --- | --- | --- | --- |
| | p_sau_h_channel_on | on | | H = heading channel, on for the player on every handover, any cause (press) |
| wait_s(0.5) | | | | momentary button (`default_square_button`) -- held 0.5 s before release, debug 2026-11-29 defect 4 |
| | p_sau_h_channel_on | off | | H channel on button, release |
| | p_sau_k_channel_on | on | | K = bank channel, on for the player on every handover, any cause (press) |
| wait_s(0.5) | | | | same momentary-release hold as the H channel above |
| | p_sau_k_channel_on | off | | K channel on button, release |
| | p_sau_t_channel_on | on | | T = pitch channel, on for the player on every handover, any cause (press) |
| wait_s(0.5) | | | | same momentary-release hold as the H channel above |
| | p_sau_t_channel_on | off | | T channel on button, release |
| | p_spuu_power | on | | adjustable stops (SPUU-52) back on for the player on every handover (user, 2026-11-28, option 2) |
