scoreboard players add #n dp_t 1
execute as @a at @s if block ~ ~-1 ~ minecraft:gold_block run scoreboard players set #g dp_t 1
execute as @a at @s unless block ~ ~-1 ~ minecraft:gold_block run scoreboard players set #g dp_t 0
execute as @a at @s if block ~ ~-1 ~ #dptest:marked run scoreboard players set #tag dp_t 1
execute as @a at @s unless block ~ ~-1 ~ #dptest:marked run scoreboard players set #tag dp_t 0
execute as @a at @s if predicate dptest:is_day run scoreboard players set #day dp_t 1
execute as @a at @s unless predicate dptest:is_day run scoreboard players set #day dp_t 0
