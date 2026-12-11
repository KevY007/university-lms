"""Subject content for the demo institutions: study notes, question banks, assignment briefs,
roadmaps and tutor Q&A. All text is original, written for demonstration; it is correct at the level
of secondary school / early college courses so that the tutor and quiz tools work on it for real."""
from __future__ import annotations

SUBJECTS: dict = {}


def _subject(key: str, **kw) -> None:
    SUBJECTS[key] = kw


# ── Physics ───────────────────────────────────────────────────────────────────
_subject(
    "physics",
    docs=[
        {
            "title": "Forces and Motion",
            "sections": [
                ("1. Describing motion", [
                    "Speed is the distance travelled per unit time, measured in metres per second (m/s). Velocity is speed in a given direction, so it is a vector quantity. Acceleration is the rate of change of velocity: a = (v - u) / t, where u is the initial velocity, v the final velocity and t the time taken. A car that goes from 0 to 20 m/s in 5 seconds has an acceleration of 4 m/s squared.",
                    "A distance-time graph shows speed as its gradient; a horizontal line means the object is stationary. On a velocity-time graph the gradient gives acceleration and the area under the line gives the distance travelled.",
                ]),
                ("2. Newton's laws", [
                    "Newton's first law states that an object stays at rest, or moves with constant velocity, unless a resultant force acts on it. This property of matter is called inertia. Newton's second law states that the resultant force equals mass times acceleration, F = ma. The unit of force is the newton (N): one newton gives a mass of one kilogram an acceleration of one metre per second squared.",
                    "Newton's third law states that when one body exerts a force on another, the second exerts an equal and opposite force on the first. A rocket moves forward because it pushes hot gas backwards.",
                ]),
                ("3. Friction and momentum", [
                    "Friction is a force that opposes motion between two surfaces in contact. It converts kinetic energy into heat, which is why brakes get hot. Lubricants reduce friction by keeping surfaces apart. Air resistance is a form of friction that increases with speed; a falling object reaches terminal velocity when air resistance equals its weight.",
                    "Momentum is mass multiplied by velocity, p = mv, and is measured in kilogram metres per second. In a closed system total momentum is conserved: in a collision the momentum before equals the momentum after.",
                ]),
            ],
        },
        {
            "title": "Electricity and Circuits",
            "sections": [
                ("1. Current, voltage and resistance", [
                    "Electric current is the flow of charge, measured in amperes (A) with an ammeter connected in series. Potential difference, or voltage, is the energy transferred per unit charge, measured in volts (V) with a voltmeter connected in parallel. Resistance, measured in ohms, is how strongly a component opposes current.",
                    "Ohm's law states that for a metallic conductor at constant temperature the current is proportional to the potential difference, V = IR. A 12 V supply across a 4 ohm resistor drives a current of 3 A.",
                ]),
                ("2. Series and parallel circuits", [
                    "In a series circuit the components are in a single loop: the same current flows through each one, the voltages add up to the supply voltage, and the total resistance is the sum of the resistances. If one bulb fails, the whole circuit breaks.",
                    "In a parallel circuit each branch is connected directly across the supply: the voltage across each branch is the same, the currents in the branches add up to the total current, and the total resistance is less than the smallest branch. Household wiring is parallel so that each appliance works independently.",
                ]),
                ("3. Electrical power", [
                    "Power is the rate of energy transfer, P = IV, measured in watts. Combining this with Ohm's law gives P = I squared times R. Energy transferred in kilowatt-hours is power in kilowatts multiplied by time in hours, and electricity bills are calculated from this quantity. A fuse contains a thin wire that melts if the current is too high, protecting the appliance and the wiring.",
                ]),
            ],
        },
    ],
    questions=[
        ("What is the SI unit of force?", ["Joule", "Newton", "Watt", "Pascal"], 1),
        ("According to Newton's second law, the resultant force on an object is equal to:", ["mass divided by acceleration", "mass multiplied by acceleration", "velocity multiplied by time", "weight divided by mass"], 1),
        ("A car accelerates from 0 to 20 m/s in 5 s. What is its acceleration?", ["2 m/s squared", "4 m/s squared", "10 m/s squared", "100 m/s squared"], 1),
        ("In a series circuit, which quantity is the same everywhere?", ["Voltage", "Resistance", "Current", "Power"], 2),
        ("A 12 V supply is connected across a 4 ohm resistor. What current flows?", ["3 A", "8 A", "16 A", "48 A"], 0),
        ("What happens to a falling object at terminal velocity?", ["It speeds up", "Air resistance equals its weight", "Its mass increases", "Gravity stops acting"], 1),
        ("Momentum is calculated as:", ["force times distance", "mass times velocity", "mass times acceleration", "speed divided by time"], 1),
        ("Why is household wiring connected in parallel?", ["It uses less wire", "Each appliance works independently", "It increases resistance", "It lowers the voltage"], 1),
    ],
    assignments=[
        ("Investigating acceleration", "Design and describe an experiment to show how the acceleration of a trolley depends on the force applied. State your variables, the equipment, how you reduce friction, and present a results table with a graph of acceleration against force."),
        ("Circuit calculations", "Solve the set of series and parallel circuit problems: find the current, the voltage across each component and the total power for each of the five circuits provided. Show every step and include units."),
    ],
    qa=[
        ("What does Newton's second law say?", "Newton's second law states that the resultant force equals mass times acceleration, F = ma; one newton gives a one kilogram mass an acceleration of one metre per second squared.", 0),
        ("What is the difference between series and parallel circuits?", "In a series circuit there is a single loop and the same current flows through every component; in a parallel circuit each branch is connected across the supply, so each has the same voltage and the currents add up.", 1),
        ("What is terminal velocity?", "A falling object reaches terminal velocity when air resistance equals its weight, so the resultant force is zero and its speed stays constant.", 0),
    ],
    roadmap=["Describing motion", "Graphs of motion", "Newton's laws", "Friction and terminal velocity", "Momentum and collisions", "Current and voltage", "Series and parallel circuits", "Power and energy"],
    clos=["Describe motion using speed, velocity and acceleration", "Apply Newton's laws to solve problems", "Analyse simple electrical circuits"],
    unanswered=["Who is the greatest physicist of all time?", "Can you explain black holes?"],
)

# ── Chemistry ─────────────────────────────────────────────────────────────────
_subject(
    "chemistry",
    docs=[
        {
            "title": "Atomic Structure and the Periodic Table",
            "sections": [
                ("1. Inside the atom", [
                    "An atom has a tiny, dense nucleus containing protons and neutrons, surrounded by electrons in shells. A proton has a relative charge of +1 and a relative mass of 1; a neutron has no charge and a relative mass of 1; an electron has a charge of -1 and a negligible mass. In a neutral atom the number of protons equals the number of electrons.",
                    "The atomic number is the number of protons and defines the element. The mass number is the total number of protons and neutrons. Isotopes are atoms of the same element with the same number of protons but different numbers of neutrons, such as carbon-12 and carbon-14.",
                ]),
                ("2. Electron arrangement", [
                    "Electrons occupy shells around the nucleus. The first shell holds a maximum of 2 electrons, and the second and third shells hold up to 8 each. Sodium, with 11 electrons, is arranged 2.8.1. The number of electrons in the outer shell determines the chemical properties of an element and its group in the periodic table.",
                ]),
                ("3. The periodic table", [
                    "Elements are arranged in order of increasing atomic number. Elements in the same group have the same number of outer electrons and therefore similar properties. The alkali metals of Group 1 are soft, react vigorously with water and become more reactive down the group. The noble gases of Group 0 have full outer shells, so they are unreactive. The halogens of Group 7 become less reactive down the group.",
                ]),
            ],
        },
        {
            "title": "Rates of Reaction, Acids and Bases",
            "sections": [
                ("1. Rates of reaction", [
                    "The rate of a reaction is how quickly reactants are used up or products form. Reactions happen when particles collide with enough energy, called the activation energy. Raising the temperature, increasing the concentration of a solution, increasing the surface area of a solid or adding a catalyst all increase the rate. A catalyst speeds up a reaction without being used up.",
                    "A common practical measures the volume of gas produced over time when magnesium reacts with hydrochloric acid. The graph is steepest at the start and flattens when one reactant is used up.",
                ]),
                ("2. Acids, bases and neutralisation", [
                    "Acids release hydrogen ions in water and have a pH below 7; alkalis release hydroxide ions and have a pH above 7; pure water is neutral at pH 7. Universal indicator turns red in strong acids and purple in strong alkalis. Neutralisation is the reaction of an acid with a base to form a salt and water, for example hydrochloric acid plus sodium hydroxide gives sodium chloride plus water.",
                    "Strong acids such as hydrochloric acid ionise completely in water, while weak acids such as ethanoic acid ionise only partly. The concentration of an acid and its strength are different ideas.",
                ]),
            ],
        },
    ],
    questions=[
        ("What is the relative charge of an electron?", ["+1", "0", "-1", "-2"], 2),
        ("How many electrons can the first shell hold?", ["2", "4", "8", "18"], 0),
        ("Isotopes of an element have the same number of:", ["neutrons", "protons", "nucleons", "shells"], 1),
        ("The electron arrangement of sodium (11 electrons) is:", ["2.8.1", "2.8.8.1", "2.9", "11"], 0),
        ("Which change would NOT increase the rate of a reaction?", ["Raising the temperature", "Adding a catalyst", "Increasing surface area", "Lowering the concentration"], 3),
        ("A solution has a pH of 2. It is:", ["a weak alkali", "neutral", "a strong acid", "a weak base"], 2),
        ("Neutralisation produces:", ["a salt and water", "hydrogen and oxygen", "an acid and a base", "carbon dioxide only"], 0),
        ("Why are the noble gases unreactive?", ["They are heavy", "They have full outer shells", "They are liquids", "They have one outer electron"], 1),
    ],
    assignments=[
        ("Periodic table trends", "Write a report on the trends in reactivity of the Group 1 and Group 7 elements. Explain each trend in terms of electron arrangement and include electron diagrams for lithium, sodium and potassium."),
        ("Rates of reaction practical", "Plan an investigation into how the concentration of hydrochloric acid affects the rate of reaction with magnesium. Identify the variables, describe how you would collect results, and explain the expected graph using collision theory."),
    ],
    qa=[
        ("What is an isotope?", "Isotopes are atoms of the same element with the same number of protons but different numbers of neutrons, such as carbon-12 and carbon-14.", 0),
        ("How many electrons fit in each shell?", "The first shell holds a maximum of 2 electrons, and the second and third shells hold up to 8 each; sodium, with 11 electrons, is arranged 2.8.1.", 0),
        ("What does a catalyst do?", "A catalyst speeds up a reaction without being used up, because it provides a route with a lower activation energy.", 1),
    ],
    roadmap=["Atoms and elements", "Electron arrangement", "The periodic table", "Group 1 and Group 7", "Rates of reaction", "Collision theory", "Acids and alkalis", "Neutralisation and salts"],
    clos=["Describe atomic structure and electron arrangement", "Explain periodic trends", "Investigate rates of reaction and acid-base reactions"],
    unanswered=["What will the periodic table look like in 100 years?", "Who discovered the first element?"],
)

# ── Biology ───────────────────────────────────────────────────────────────────
_subject(
    "biology",
    docs=[
        {
            "title": "Cell Structure and Transport",
            "sections": [
                ("1. Cells", [
                    "All living things are made of cells. Animal cells have a nucleus that holds genetic material, cytoplasm where chemical reactions take place, a cell membrane that controls what enters and leaves, and mitochondria where aerobic respiration releases energy. Plant cells have all of these as well as a rigid cell wall made of cellulose, chloroplasts for photosynthesis and a large permanent vacuole filled with cell sap.",
                    "Bacterial cells are much smaller and have no nucleus: their DNA floats freely in the cytoplasm, sometimes with extra small rings called plasmids.",
                ]),
                ("2. Moving substances", [
                    "Diffusion is the net movement of particles from a region of higher concentration to a region of lower concentration, down a concentration gradient. It needs no energy. Oxygen diffuses from the air in the alveoli into the blood this way. Osmosis is the diffusion of water through a partially permeable membrane from a dilute solution to a more concentrated one.",
                    "Active transport moves substances against a concentration gradient and needs energy from respiration. Root hair cells use it to take up mineral ions from the soil, even when the concentration in the soil is lower than inside the cell.",
                ]),
            ],
        },
        {
            "title": "Photosynthesis and Respiration",
            "sections": [
                ("1. Photosynthesis", [
                    "Photosynthesis is the process by which plants make glucose using light energy. Carbon dioxide plus water, in the presence of light and chlorophyll, produces glucose and oxygen. It takes place mainly in the chloroplasts of leaf cells. The rate of photosynthesis is limited by light intensity, carbon dioxide concentration and temperature, whichever is in shortest supply.",
                    "The glucose made is used for respiration, converted into starch for storage, or into cellulose and proteins for growth. Leaves are thin and broad with many stomata so that gases can diffuse in and out easily.",
                ]),
                ("2. Respiration", [
                    "Respiration releases energy from glucose in every living cell. Aerobic respiration uses oxygen: glucose plus oxygen produces carbon dioxide and water, releasing a large amount of energy. Anaerobic respiration happens without oxygen and releases less energy; in muscles it produces lactic acid, and in yeast it produces ethanol and carbon dioxide.",
                    "During vigorous exercise the muscles may not receive enough oxygen, so anaerobic respiration builds up an oxygen debt that is repaid by heavy breathing afterwards.",
                ]),
            ],
        },
    ],
    questions=[
        ("Which part of a plant cell is NOT found in an animal cell?", ["Nucleus", "Cell wall", "Cell membrane", "Mitochondria"], 1),
        ("Where does aerobic respiration mainly take place?", ["Nucleus", "Chloroplast", "Mitochondria", "Ribosome"], 2),
        ("Diffusion is the movement of particles:", ["against a concentration gradient using energy", "from high to low concentration", "of water only", "through a cell wall only"], 1),
        ("What is osmosis?", ["Movement of water through a partially permeable membrane", "Movement of glucose into cells", "Active uptake of ions", "Release of energy from food"], 0),
        ("Which is a limiting factor of photosynthesis?", ["Light intensity", "Cell wall thickness", "Number of nuclei", "Soil colour"], 0),
        ("The products of photosynthesis are:", ["carbon dioxide and water", "glucose and oxygen", "lactic acid and energy", "starch and nitrogen"], 1),
        ("In muscles, anaerobic respiration produces:", ["ethanol", "lactic acid", "oxygen", "glucose"], 1),
        ("Why do root hair cells use active transport?", ["To take in ions against a concentration gradient", "To release oxygen", "To make glucose", "To store starch"], 0),
    ],
    assignments=[
        ("Osmosis in potato", "Plan and carry out an investigation of how the concentration of sugar solution affects the mass of potato cylinders. Record your results in a table, plot a graph and explain the pattern using osmosis."),
        ("Factors limiting photosynthesis", "Using the data supplied, plot the rate of photosynthesis against light intensity and against temperature, identify the limiting factor in each region of the graphs, and explain your reasoning."),
    ],
    qa=[
        ("What is the difference between diffusion and active transport?", "Diffusion moves particles from high to low concentration and needs no energy, while active transport moves substances against a concentration gradient and needs energy from respiration.", 1),
        ("What are the products of aerobic respiration?", "Aerobic respiration uses glucose and oxygen and produces carbon dioxide and water, releasing a large amount of energy.", 1),
        ("Where does photosynthesis happen?", "Photosynthesis takes place mainly in the chloroplasts of leaf cells, using chlorophyll to capture light energy.", 0),
    ],
    roadmap=["Plant and animal cells", "Microscopy", "Diffusion", "Osmosis", "Active transport", "Photosynthesis", "Limiting factors", "Respiration"],
    clos=["Compare plant, animal and bacterial cells", "Explain how substances move in and out of cells", "Describe photosynthesis and respiration"],
    unanswered=["Did dinosaurs have feathers?", "How long can a person live without sleep?"],
)

# ── Mathematics ───────────────────────────────────────────────────────────────
_subject(
    "mathematics",
    docs=[
        {
            "title": "Algebra and Quadratic Equations",
            "sections": [
                ("1. Expressions and equations", [
                    "To solve a linear equation, perform the same operation on both sides until the unknown stands alone. For 3x + 5 = 20, subtract 5 to give 3x = 15, then divide by 3 to find x = 5. Brackets are expanded by multiplying every term inside: 2(x + 4) = 2x + 8. Like terms can be collected, so 3x + 2x = 5x.",
                ]),
                ("2. Quadratic equations", [
                    "A quadratic equation has the form ax squared + bx + c = 0 with a not equal to zero. It can be solved by factorising: x squared + 5x + 6 = 0 factorises to (x + 2)(x + 3) = 0, so x = -2 or x = -3. When factorising is difficult, use the quadratic formula x = (-b plus or minus the square root of (b squared - 4ac)) / 2a.",
                    "The expression b squared - 4ac is called the discriminant. If it is positive there are two real roots, if it is zero there is one repeated root and if it is negative there are no real roots. The graph of a quadratic is a parabola that crosses the x-axis at its real roots.",
                ]),
            ],
        },
        {
            "title": "Trigonometry and Introduction to Differentiation",
            "sections": [
                ("1. Right-angled triangles", [
                    "In a right-angled triangle the three main ratios are sine = opposite / hypotenuse, cosine = adjacent / hypotenuse and tangent = opposite / adjacent, remembered as SOH CAH TOA. Pythagoras' theorem states that the square of the hypotenuse equals the sum of the squares of the other two sides. In a triangle with sides 3 and 4 the hypotenuse is 5.",
                ]),
                ("2. Differentiation", [
                    "Differentiation finds the gradient of a curve at any point. For a power term, the derivative of x to the power n is n times x to the power n - 1. So the derivative of 3x cubed is 9x squared, and the derivative of a constant is zero. The derivative of y = x squared + 4x is 2x + 4.",
                    "A stationary point occurs where the derivative equals zero. Setting 2x + 4 = 0 gives x = -2, which is the minimum point of the parabola y = x squared + 4x.",
                ]),
            ],
        },
    ],
    questions=[
        ("Solve 3x + 5 = 20.", ["x = 5", "x = 15", "x = 25/3", "x = 8"], 0),
        ("What are the solutions of x squared + 5x + 6 = 0?", ["x = 2 or 3", "x = -2 or -3", "x = 1 or 6", "x = -1 or -6"], 1),
        ("The discriminant of a quadratic is:", ["b squared - 4ac", "b squared + 4ac", "2a", "-b / 2a"], 0),
        ("If the discriminant is negative, the quadratic has:", ["two real roots", "one repeated root", "no real roots", "three roots"], 2),
        ("In a right-angled triangle, sine of an angle is:", ["adjacent / hypotenuse", "opposite / adjacent", "opposite / hypotenuse", "hypotenuse / opposite"], 2),
        ("A right-angled triangle has shorter sides 3 and 4. The hypotenuse is:", ["5", "6", "7", "25"], 0),
        ("What is the derivative of 3x cubed?", ["3x squared", "9x squared", "9x cubed", "x to the power 4"], 1),
        ("Where does y = x squared + 4x have its minimum?", ["x = -4", "x = -2", "x = 0", "x = 2"], 1),
    ],
    assignments=[
        ("Quadratic problem set", "Solve the twelve quadratic equations on the sheet using factorising or the formula, state the nature of the roots for each using the discriminant, and sketch two of the graphs showing the roots and the vertex."),
        ("Trigonometry in context", "A ladder leans against a wall. Use sine, cosine and tangent to answer the five questions about its angle and height, and show your working in full."),
    ],
    qa=[
        ("What is the discriminant?", "The expression b squared - 4ac is called the discriminant: positive means two real roots, zero means one repeated root and negative means no real roots.", 0),
        ("How do I differentiate a power of x?", "For a power term, the derivative of x to the power n is n times x to the power n - 1, so the derivative of 3x cubed is 9x squared.", 1),
        ("What does SOH CAH TOA stand for?", "In a right-angled triangle sine = opposite / hypotenuse, cosine = adjacent / hypotenuse and tangent = opposite / adjacent, remembered as SOH CAH TOA.", 1),
    ],
    roadmap=["Linear equations", "Expanding and factorising", "Quadratic equations", "The quadratic formula", "The discriminant and graphs", "Right-angled trigonometry", "Differentiation", "Stationary points"],
    clos=["Solve linear and quadratic equations", "Apply trigonometric ratios", "Differentiate simple functions and find stationary points"],
    unanswered=["Is mathematics invented or discovered?", "What is the largest prime number?"],
)

# ── English ───────────────────────────────────────────────────────────────────
_subject(
    "english",
    docs=[
        {
            "title": "Writing Clear Essays",
            "sections": [
                ("1. Structure", [
                    "A strong essay has an introduction, a body and a conclusion. The introduction states the question in your own words and gives your overall position in a clear thesis sentence. Each body paragraph should make one point, support it with evidence or an example and explain how it answers the question. The conclusion summarises the argument without simply repeating it.",
                    "A useful paragraph pattern is Point, Evidence, Explanation, Link, often written PEEL. The linking sentence connects the paragraph back to the question and prepares the reader for the next point.",
                ]),
                ("2. Clear sentences", [
                    "Prefer short, direct sentences and the active voice: write 'the committee approved the plan' rather than 'the plan was approved by the committee'. Cut filler words such as 'very' and 'really', and choose precise verbs. Use linking words such as however, therefore and in addition to show how ideas connect, but avoid using the same connective every time.",
                    "Always proofread aloud. Check subject-verb agreement, consistent tense, punctuation of lists and the use of apostrophes: it's means it is, whereas its shows possession.",
                ]),
            ],
        },
        {
            "title": "Reading Comprehension Strategies",
            "sections": [
                ("1. Reading actively", [
                    "Before reading a passage, look at the title, any headings and the questions so that you know what to look for. As you read, underline key ideas and note the writer's purpose: to inform, persuade, entertain or describe. Skimming gives the overall idea, while scanning finds a specific fact such as a date or a name.",
                ]),
                ("2. Answering questions", [
                    "Read each question carefully and notice the command word. 'Identify' needs a short fact from the text, 'explain' needs a reason, and 'compare' needs similarities and differences. Support inferences with a short quotation and say what it suggests. Write in complete sentences and use your own words unless a quotation is asked for.",
                    "When a question asks about the writer's tone, look at word choices. Words such as 'disastrous' and 'shocking' suggest a critical tone, while 'delightful' suggests approval.",
                ]),
            ],
        },
    ],
    questions=[
        ("What does the PEEL paragraph pattern stand for?", ["Point, Evidence, Explanation, Link", "Plan, Edit, Express, Learn", "Paragraph, Example, End, Link", "Point, Event, Emotion, Language"], 0),
        ("Where should the thesis sentence appear?", ["In the introduction", "In the conclusion only", "In every sentence", "In the title only"], 0),
        ("Which sentence uses the active voice?", ["The plan was approved by the committee.", "The committee approved the plan.", "The plan has been approved.", "Approval was given."], 1),
        ("Which word means 'it is'?", ["its", "it's", "its'", "its is"], 1),
        ("Scanning a text is used to:", ["get the overall idea", "find a specific fact", "check spelling", "judge the tone"], 1),
        ("The command word 'explain' requires you to:", ["list facts", "give a reason", "copy a quotation", "give an opinion without support"], 1),
        ("The word 'disastrous' suggests a:", ["critical tone", "joyful tone", "neutral tone", "humorous tone"], 0),
        ("What should a conclusion do?", ["Introduce a new argument", "Summarise the argument without repeating it", "List every example again", "Ask the reader a question only"], 1),
    ],
    assignments=[
        ("Argumentative essay", "Write a 500-word essay answering the question: 'Should schools start later in the morning?' Use the PEEL structure, include at least two pieces of evidence and finish with a clear conclusion."),
        ("Comprehension passage", "Read the extract provided and answer the ten questions. Identify the writer's purpose, support three inferences with quotations and comment on the tone of the final paragraph."),
    ],
    qa=[
        ("What does PEEL mean?", "A useful paragraph pattern is Point, Evidence, Explanation, Link, often written PEEL; the linking sentence connects the paragraph back to the question.", 0),
        ("When do I use its and it's?", "It's means it is, whereas its shows possession, so check apostrophes when you proofread.", 0),
        ("How do I answer an 'explain' question?", "The command word 'explain' needs a reason, so give your point and then say why, using your own words and a short quotation when you can.", 1),
    ],
    roadmap=["Essay structure", "Writing introductions", "Paragraphs with PEEL", "Clear sentences", "Proofreading", "Reading actively", "Answering questions", "Tone and inference"],
    clos=["Plan and structure a clear essay", "Write accurate, concise sentences", "Read and respond to unseen passages"],
    unanswered=["Who is the best writer in history?", "Can you write my essay for me?"],
)

# ── Computer science ──────────────────────────────────────────────────────────
_subject(
    "computer_science",
    docs=[
        {
            "title": "Algorithms and Flowcharts",
            "sections": [
                ("1. What is an algorithm?", [
                    "An algorithm is a finite sequence of clear steps that solves a problem. Every algorithm has inputs, a process and outputs. Good algorithms are unambiguous, finish after a finite number of steps and produce the correct result for every valid input. They can be written as ordinary-language steps, as pseudocode or drawn as flowcharts.",
                    "Flowcharts use standard shapes: an oval for start and end, a rectangle for a process, a parallelogram for input and output, and a diamond for a decision with two exits labelled yes and no.",
                ]),
                ("2. Searching and sorting", [
                    "Linear search checks each item in turn until the target is found; it works on any list but may need to look at every item. Binary search works only on a sorted list: it compares the target with the middle item and discards half of the remaining list each time, so it is much faster on large lists.",
                    "Bubble sort repeatedly compares neighbouring items and swaps them when they are in the wrong order; the pass is repeated until no swaps are needed. It is simple but slow for large lists.",
                ]),
            ],
        },
        {
            "title": "Binary and Data Representation",
            "sections": [
                ("1. Binary numbers", [
                    "Computers store everything as binary digits, or bits, because electronic circuits have two states: on and off. Binary is base 2, so the place values from the right are 1, 2, 4, 8, 16 and so on. The binary number 1011 equals 8 + 2 + 1 = 11 in denary. Eight bits make a byte, which can represent 256 different values.",
                    "Hexadecimal is base 16 and uses the digits 0 to 9 and the letters A to F. It is a compact way to write binary: each hexadecimal digit stands for four bits, so the byte 11111111 is written FF.",
                ]),
                ("2. Text, images and sound", [
                    "Characters are stored as numbers using a character set such as ASCII, in which the capital letter A is 65. Images are made of pixels, each stored as a binary colour value; more pixels and more colour depth give better quality and larger files. Sound is stored by sampling the wave many times per second, and a higher sample rate gives a more accurate recording but also a bigger file.",
                ]),
            ],
        },
    ],
    questions=[
        ("Which flowchart shape represents a decision?", ["Oval", "Rectangle", "Parallelogram", "Diamond"], 3),
        ("A binary search can only be used on a list that is:", ["short", "sorted", "numeric only", "unsorted"], 1),
        ("What does bubble sort do?", ["Splits the list in half", "Swaps neighbouring items that are out of order", "Counts the items", "Searches for the largest item only"], 1),
        ("What is the denary value of binary 1011?", ["9", "10", "11", "13"], 2),
        ("How many different values can one byte represent?", ["8", "16", "128", "256"], 3),
        ("Which hexadecimal value equals the byte 11111111?", ["F1", "FF", "1F", "88"], 1),
        ("In ASCII, the capital letter A is represented by:", ["1", "65", "97", "255"], 1),
        ("Increasing the sample rate of a sound recording:", ["reduces quality", "increases accuracy and file size", "reduces file size", "has no effect"], 1),
    ],
    assignments=[
        ("Algorithm design", "Write pseudocode and draw a flowchart for an algorithm that reads ten test marks, calculates the average and outputs whether each mark is above or below it. Trace your algorithm using a table with sample data."),
        ("Number systems", "Convert the numbers on the worksheet between binary, denary and hexadecimal, and explain how the number of bits in a pixel affects the size of an image file."),
    ],
    qa=[
        ("How is binary search different from linear search?", "Linear search checks each item in turn, while binary search works only on a sorted list and discards half of the remaining list each time, so it is much faster on large lists.", 1),
        ("What is a byte?", "Eight bits make a byte, which can represent 256 different values; hexadecimal writes each group of four bits as one digit.", 0),
        ("How do computers store images?", "Images are made of pixels, each stored as a binary colour value; more pixels and more colour depth give better quality and larger files.", 1),
    ],
    roadmap=["What is an algorithm", "Flowcharts and pseudocode", "Linear and binary search", "Bubble sort", "Binary numbers", "Hexadecimal", "Text and images", "Sound and file size"],
    clos=["Design and trace simple algorithms", "Convert between number systems", "Explain how data is represented"],
    unanswered=["Will AI take over the world?", "What is the best programming language?"],
)

# ── Economics ─────────────────────────────────────────────────────────────────
_subject(
    "economics",
    docs=[
        {
            "title": "Demand and Supply",
            "sections": [
                ("1. Demand", [
                    "Demand is the quantity of a good that consumers are willing and able to buy at each price. The law of demand says that, other things being equal, as the price rises the quantity demanded falls, so the demand curve slopes downwards. A change in price causes a movement along the curve, while a change in income, tastes or the price of related goods shifts the whole curve.",
                ]),
                ("2. Supply and equilibrium", [
                    "Supply is the quantity producers are willing to sell at each price, and the supply curve slopes upwards because higher prices make production more profitable. Market equilibrium occurs where demand equals supply; this price is called the equilibrium price. If the price is above equilibrium there is a surplus and prices tend to fall; if it is below there is a shortage and prices tend to rise.",
                    "Price elasticity of demand measures how much the quantity demanded changes when price changes. Demand is elastic when the percentage change in quantity is greater than the percentage change in price, which is typical for luxury goods with many substitutes. Necessities such as salt and basic medicine tend to be inelastic.",
                ]),
            ],
        },
        {
            "title": "Inflation and Economic Growth",
            "sections": [
                ("1. Inflation", [
                    "Inflation is a sustained rise in the general level of prices, which reduces the purchasing power of money. It is usually measured by the percentage change in a consumer price index over a year. Demand-pull inflation happens when total demand grows faster than the economy's ability to produce, while cost-push inflation happens when the costs of production, such as wages or energy, rise.",
                    "High inflation hurts people on fixed incomes and savers, because money buys less each year, but it can reduce the real value of debts. Central banks control inflation mainly by changing the interest rate: raising it makes borrowing more expensive and reduces spending.",
                ]),
                ("2. Economic growth", [
                    "Economic growth is an increase in the total output of an economy over time, measured by the percentage change in real gross domestic product (GDP). Growth can come from more resources, such as labour and capital, or from better productivity through education, technology and investment. Higher growth tends to raise living standards, but it can also cause pollution and widen inequality if the benefits are not shared.",
                ]),
            ],
        },
    ],
    questions=[
        ("According to the law of demand, when price rises:", ["quantity demanded rises", "quantity demanded falls", "supply falls", "demand shifts right"], 1),
        ("Which change shifts the whole demand curve?", ["A change in the good's own price", "A change in consumers' income", "A change in quantity supplied", "A change in equilibrium"], 1),
        ("At a price above equilibrium there is:", ["a shortage", "a surplus", "balance", "no trade"], 1),
        ("Demand is elastic when:", ["quantity changes proportionally less than price", "quantity changes proportionally more than price", "price never changes", "supply is fixed"], 1),
        ("Which is an example of cost-push inflation?", ["Rising energy costs", "Rising consumer spending", "Falling unemployment only", "Higher exports"], 0),
        ("A central bank can reduce inflation by:", ["raising interest rates", "lowering interest rates", "printing more money", "cutting taxes only"], 0),
        ("Real GDP growth measures:", ["the rise in prices", "the increase in total output over time", "the size of the national debt", "the exchange rate"], 1),
        ("Which of these is most likely to have inelastic demand?", ["Designer watches", "Basic medicine", "Holiday cruises", "Sports cars"], 1),
    ],
    assignments=[
        ("Market in equilibrium", "Choose a local market such as vegetables or mobile data. Draw a demand and supply diagram, show the equilibrium and explain with diagrams what happens to price and quantity when supply falls because of a rise in costs."),
        ("Inflation case study", "Using the data table provided, calculate the annual inflation rate for the last five years, explain two likely causes of the highest year and discuss who is helped and who is hurt by inflation."),
    ],
    qa=[
        ("What is the law of demand?", "The law of demand says that, other things being equal, as the price rises the quantity demanded falls, so the demand curve slopes downwards.", 0),
        ("What is inflation?", "Inflation is a sustained rise in the general level of prices, which reduces the purchasing power of money and is measured by the change in a consumer price index.", 0),
        ("What causes a surplus?", "If the price is above the equilibrium there is a surplus and prices tend to fall until demand equals supply.", 1),
    ],
    roadmap=["What is economics", "Demand", "Supply", "Equilibrium", "Elasticity", "Inflation", "Economic growth", "Government policy"],
    clos=["Explain demand, supply and equilibrium", "Calculate and interpret elasticity and inflation", "Discuss growth and policy"],
    unanswered=["Which stocks should I buy?", "Will the economy crash next year?"],
)

SUBJECT_KEYS = list(SUBJECTS)

FEEDBACK_REVIEW_TEXTS = [
    "Explains difficult ideas step by step and always leaves time for questions.",
    "Lessons are well organised and the examples are very helpful for revision.",
    "Good pace overall, though a few topics could use extra practice questions.",
    "Very approachable and replies to questions quickly after class.",
    "I would like more worked examples before the quizzes.",
    "The lab sessions are the best part of the course.",
]

WEEKLY_FEEDBACK_TEXTS = [
    "This week's topic was clear and the examples helped.",
    "A bit fast on the last section; I would like a recap.",
    "Enjoyed the group activity, more of these please.",
    "The practice questions were at the right level.",
    "I found the homework harder than what we covered in class.",
]

CHATROOM_TEXTS_STUDENT = [
    "Could someone share the notes from Monday?",
    "Is the deadline for the lab report still Friday?",
    "Thanks, that explanation makes sense now.",
    "Does the quiz cover chapter 3 as well?",
    "I uploaded my questions for revision, please check.",
    "Which pages should we read before the next class?",
    "Can we meet in the library to practise past questions?",
]

CHATROOM_TEXTS_TEACHER = [
    "Please bring your calculators and a notebook to the next session.",
    "I have posted the marking guide in the materials tab.",
    "Well done everyone on the last quiz; the average was very good.",
    "Reminder: the assignment closes on Friday evening.",
    "Good question. Check page 2 of the notes and we will go over it in class.",
]

ANNOUNCEMENT_TEMPLATES = [
    ("Welcome to the course", "Welcome, everyone. The notes for the first weeks are in the Materials tab and the timetable is on your Home page. Please introduce yourself in the chat."),
    ("Quiz next week", "There will be a short quiz next week covering the last two topics. It is open for a few days, so plan a time that suits you."),
    ("Assignment feedback is out", "Marks and feedback for the latest assignment are now available. Please read the comments before the next piece of work."),
    ("Revision session", "I will run an optional revision session in the last ten minutes of class. Bring your questions."),
    ("Change of room", "The next session will take place in a different room. Please check the timetable for details."),
]

FEEDBACK_BY_SCORE = [
    (85, ["Excellent work: clear, accurate and well organised.", "Very thorough answer with correct reasoning throughout."]),
    (70, ["Good work. A few steps need more detail to reach full marks.", "Solid answer; check units and labelling next time."]),
    (50, ["A fair attempt. Review the notes on the main method and try the practice questions.", "Some good ideas, but several calculations need correcting."]),
    (0, ["This needs more work. Please see me to go through the key ideas.", "Incomplete: most of the required steps are missing."]),
]
