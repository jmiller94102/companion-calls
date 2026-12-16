"""The simulated resident's card, drawn from the seed alone. Made-up people only."""
import random

# (name, pronoun)
PEOPLE = [("Mabel", "she"), ("Dorothy", "she"), ("Ines", "she"), ("Ruth", "she"),
          ("Pearl", "she"), ("Harold", "he"), ("Walter", "he"), ("Amos", "he")]
LAST_NAMES = ["Hartwell", "Okafor", "Lindqvist", "Barrera", "Pennington", "Sato", "Mulroney",
              "Delacroix"]
HISTORIES = ["taught third grade for thirty years", "ran a bakery with a sister",
             "was a bus driver in the city", "kept the books for a hardware store",
             "worked as a night nurse", "repaired radios and televisions",
             "grew up on a dairy farm and later sold insurance",
             "was a seamstress for a theatre company"]
FAMILY = ["a daughter, Joan, who calls on weekends", "a son, Peter, who lives two states away",
          "a granddaughter, Maya, studying to be a vet", "a nephew, Sam, who visits monthly",
          "two sons, Luis and Marco", "a younger brother, Frank, in Oregon"]
FRIENDS = ["June from down the hall", "Bernice from the card table", "Otto, who gardens next door",
           "Celia from the choir", "Ray, who saves the crossword", "Nadine from movie night"]
STORIES = ["the night the power went out and everyone played cards by candlelight",
           "driving to the coast in a car with no heater",
           "the goat that got into the church picnic",
           "winning a pie contest with a borrowed recipe",
           "getting snowed in at the train station",
           "the first television on the street and all the neighbors coming over",
           "dancing with a stranger who turned out to be the mayor"]
HOBBIES = ["tomato plants", "mystery novels", "baseball on the radio", "knitting",
           "jigsaw puzzles", "bird watching", "old dance records"]
HEARING = ["misses words said quickly and asks to hear them again",
           "hears poorly on the left side", "has a hearing aid that whistles",
           "sometimes answers the wrong question"]
HABITS = ["rambles into side stories", "laughs at their own jokes",
          "trails off mid-sentence", "says 'well, now' before answering",
          "circles back to the weather", "asks the caller how they are"]


def draw_persona(seed: int) -> dict:
    """The same seed always gives the same card."""
    rng = random.Random(f"persona:{seed}")
    name, pronoun = rng.choice(PEOPLE)
    return {
        "name": name,
        "pronoun": pronoun,
        "last_name": rng.choice(LAST_NAMES),
        "age": rng.randint(76, 92),
        "history": rng.choice(HISTORIES),
        "family": rng.sample(FAMILY, 2),
        "friends": rng.sample(FRIENDS, 2),
        "hobbies": rng.sample(HOBBIES, 2),
        "favorite_story": rng.choice(STORIES),
        "hearing_problem": rng.choice(HEARING),
        "habits": rng.sample(HABITS, 2),
        # Added to the chance of a long pause for each simulated day. 0 means no decline.
        "decline": {"long_pause_per_day": rng.choice([0.0, 0.001, 0.002, 0.004])},
    }
