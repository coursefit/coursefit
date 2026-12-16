# CourseFit model benchmark, 2026-12-15 06:15 UTC

## Settings

- Models: google/gemini-3.1-flash-lite, anthropic/claude-sonnet-4.6
- Scenarios: S1, S2, S7
- Snapshot: `roster-SP27.json sha256:436f3ba7fad8d93278d228f9122e8518c3dc4cf965b47932c73d6b5795c80b46`
- Rule file: `2026-27.yaml` sha256:22ea4fdc56f4e0cc572e1c5270840ccd2134f440bb1bff2ef9a8cd78005b0711
- Scenario file `S1.yaml` sha256:3e97cd1bae753ee96774cd7e738fb656b2a3272b5e2bc92f04375463c4966a44
- Scenario file `S2.yaml` sha256:3cd38cf482cfa9788bfa619368a0a6a16cc4875c312734bf246359733224cb04
- Scenario file `S7.yaml` sha256:20b7b673fa84e0aa48857f582b1a7881f9db687e9a70660f104c62baf656173f
- Commit: `336b23a26785d9fdc8dbd476142243ecf24955e6`
- Repeat: 1; spending cap: $5.00
- Models that answered: google/gemini-3.1-flash-lite, anthropic/claude-sonnet-4.6
- Python 3.12.5; finished 2026-12-15 06:18:24 UTC

## Summary by model

| Model | Runs | Completed | Failed | Skipped (cap) | Violations | Median shortlist s | Range s | Met 60 s | Total cost | Cost per run | Mean questions | Expected hits | Default answers |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| google/gemini-3.1-flash-lite | 3 | 3 | 0 | 0 | 0 | 5.4 | 4.2-5.5 | 3/3 | $0.0207 | $0.0069 | 2.7 | 0/7 | 0 |
| anthropic/claude-sonnet-4.6 | 3 | 1 | 1 | 0 | 0 | 42.5 | 42.5-42.5 | 1/1 | >= $0.1883 | - | 5.0 | 0/7 | 0 |

Some attempts reported no cost, so totals marked `>=` are lower bounds, and the spending cap was checked against a lower bound (NFR-U8-C2).

## Runs

| Scenario | Model | Repeat | Outcome | Questions | Shortlist s | Margin to 60 s | Met 60 s | Cost | Violations | Expected hits | Interpretation OK |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | google/gemini-3.1-flash-lite | 1 | results | 4 | 5.4 | 54.6 | yes | $0.0092 | 0 | 0/3 | no |
| S2 | google/gemini-3.1-flash-lite | 1 | results | 0 | 5.5 | 54.5 | yes | $0.0041 | 0 | 0/3 | - |
| S7 | google/gemini-3.1-flash-lite | 1 | results | 4 | 4.2 | 55.8 | yes | $0.0074 | 0 | 0/1 | no |
| S1 | anthropic/claude-sonnet-4.6 | 1 | failed (model_unavailable) | 5 | - | - | - | >= $0.0656 | 0 | 0/3 | - |
| S2 | anthropic/claude-sonnet-4.6 | 1 | results | 0 | 42.5 | 17.5 | yes | >= $0.0311 | 0 | 0/3 | - |
| S7 | anthropic/claude-sonnet-4.6 | 1 | no_shortlist | 10 | - | - | - | $0.0916 | 0 | 0/1 | no |

Shortlist latency is measured in process. Production adds the MCP host, API Gateway, Lambda and network overhead, which U6's deployment checks measure (NFR-U8-P1).

## Shortlists and conversations

### S1

#### google/gemini-3.1-flash-lite, repeat 1: results

1. Student: I work Fridays after noon, and I'm interested in data analysis.
   - Model asks: Are you interested in courses that emphasize hands-on projects with real-world datasets, or do you prefer a focus on theoretical foundations of data analysis?
   - question, 2.8 s
2. Profile (interested): Data analysis and data science: working with real datasets, statistics and visualization.
   - Read as: The student provided their interest in data analysis, statistics, and visualization.
   - Model asks: Are you primarily interested in applying data science techniques to specific domains like finance, healthcare, or social sciences, or are you looking for courses focused on the underlying algorithmic and theoretical foundations?
   - question, 3.7 s
3. Profile (interested): Data analysis and data science: working with real datasets, statistics and visualization.
   - Read as: The student's preference was parsed into an existing constraint operation.
   - Model asks: Are you primarily interested in courses that focus on theoretical statistical foundations or those that emphasize practical application with software tools like Python or R?
   - question, 4.0 s
4. Profile (interested): Data analysis and data science: working with real datasets, statistics and visualization.
   - Model asks: Are you primarily interested in courses that focus on theoretical foundations of statistics or those that prioritize applied projects using real-world datasets?
   - question, 2.3 s
5. Profile (interested): Data analysis and data science: working with real datasets, statistics and visualization.
   - Read as: The student clarified their interest in applied projects vs theory through their initial message.
   - Read as: Answering a few questions about your interests could improve these results.
   - results, 5.4 s

| Rank | Course | Title | Hit | Explanation |
|---|---|---|---|---|
| 1 | CS 5304 | Data Science in the Wild |  | This course offers a comprehensive deep dive into the data science pipeline, including exploratory data analysis, modeling, and visualization. |
| 2 | INFO 5368 | Practical Applications in Machine Learning (PAML) |  | This course focuses directly on practical machine learning applications and the full data pipeline using real-world datasets. |
| 3 | STSCI 4881 | Sports Analytics |  | This course integrates statistics, visualization, and machine learning specifically applied to sports datasets. |
| 4 | ORIE 3120 | Practical Tools for Operations Research, Machine Learning and Data Science |  | This course provides broad practical experience in data science, statistics, and machine learning tools applied to business domains. |
| 5 | STSCI 4725 | Data Analysis with Tree-Based Methods |  | This course focuses on advanced statistical learning methods and specifically uses real data to practice these techniques. |

#### anthropic/claude-sonnet-4.6, repeat 1: failed

1. Student: I work Fridays after noon, and I'm interested in data analysis.
   - Read as: Student has a work commitment on Fridays after noon; this has been added as a hard scheduling constraint
   - Model asks: Are you looking for courses that teach data analysis tools and techniques hands-on (like Python, R, or SQL), or are you more interested in the theoretical and mathematical foundations behind data analysis?
   - question, 7.6 s
2. Profile (interested): Data analysis and data science: working with real datasets, statistics and visualization.
   - Read as: Student explicitly mentioned real datasets, statistics, and visualization as focal areas
   - Read as: Career direction likely oriented toward data roles but not yet confirmed
   - Model asks: Great — data analysis and data science with real datasets, statistics, and visualization noted! Are you looking for courses that teach hands-on tools and techniques (like Python, R, or SQL), or are you more interested in the theoretical and mathematical foundations behind data analysis? Or both?
   - question, 6.0 s
3. Profile (interested): Data analysis and data science: working with real datasets, statistics and visualization.
   - Read as: Student confirmed interest in data analysis and data science with real datasets, statistics, and visualization. Pending clarification about hands-on tools vs. theoretical foundations still open — awaiting student response.
   - Model asks: Are you looking for courses at a specific level — like intro courses to build foundational skills, or more advanced courses assuming you already know the basics?
   - question, 6.8 s
4. Profile (level): I'm a sophomore. I know some Python and have taken one statistics course.
   - Read as: Student is a sophomore with some Python experience and one statistics course completed. This suggests they are past true beginner level but not yet advanced — intermediate-level courses are likely a good fit.
   - Model asks: Do you have any experience with programming languages like Python or R, or are you starting from scratch?
   - question, 5.1 s
5. Profile (experience): I'm a sophomore. I know some Python and have taken one statistics course.
   - Read as: Student is a sophomore with some Python experience and one statistics course completed. They are not starting from scratch with programming.
   - Model asks: Have you taken any machine learning courses before, or is that an area you'd like to explore for the first time?
   - question, 7.0 s
6. Profile (area): Data analysis and data science: working with real datasets, statistics and visualization.
   - error, 45.0 s

### S2

#### google/gemini-3.1-flash-lite, repeat 1: results

1. Student: Just show me some interesting courses, I don't have a requirement.
   - Read as: User requested courses without specific constraints or requirements.
   - Read as: Answering a few questions about your interests could improve these results.
   - results, 5.5 s

| Rank | Course | Title | Hit | Explanation |
|---|---|---|---|---|
| 1 | STSCI 2100 | Introductory Statistics and Data Science |  | This course provides a comprehensive introduction to statistical methods, covering data exploration, gathering, probability, and inference, making it suitable for those seeking a foundational understanding of data analysis. |
| 2 | STSCI 4100 | Multivariate Analysis |  | This course focuses on applied multivariate statistical analysis and data handling, specifically incorporating data cleaning and web-scraping alongside visualization techniques. |
| 3 | ORIE 3741 | Learning with Big Messy Data |  | This course addresses advanced techniques for handling large, complex datasets, covering essential data science tasks like cleaning, feature engineering, and scalable learning algorithms. |
| 4 | COMM 2820 | Research Methods in Communication Studies |  | This course bridges communication research with statistical analysis, teaching students to conduct empirical social scientific research and use specific software for data manipulation. |
| 5 | STSCI 3200 | Statistics II |  | This course applies linear statistical methods specifically to environmental and biological research contexts, utilizing a statistical computing environment. |

#### anthropic/claude-sonnet-4.6, repeat 1: results

1. Student: Just show me some interesting courses, I don't have a requirement.
   - Read as: Student has no stated requirements, preferences, or constraints — returning general results
   - Read as: Answering a few questions about your interests could improve these results.
   - results, 42.5 s

| Rank | Course | Title | Hit | Explanation |
|---|---|---|---|---|
| 1 | STSCI 4720 | Applied Neural Networks |  | This course offers a broad, structured survey of neural network architectures with practical applications, making it highly accessible and interesting for a student browsing without specific requirements. |
| 2 | STSCI 5720 | Applied Neural Networks |  | Identical in content to 375202-1, this course covers the same broad and engaging survey of neural network architectures and AI methodologies, offering strong general interest appeal. |
| 3 | CS 6830 | Cryptography |  | This course covers a wide range of fascinating cryptographic topics from foundational theory to exotic modern concepts, making it broadly interesting for a curious browser. |
| 4 | INFO 5555 | Health Tech, Data, and Systems |  | This course provides a broad survey of computing systems across the healthcare ecosystem, offering wide interdisciplinary appeal for a student exploring diverse topics. |
| 5 | ORIE 4350 | Introduction to Game Theory |  | This course offers a broad mathematical survey of game theory with real-world applications, making it intellectually engaging for a general browser. |

### S7

#### google/gemini-3.1-flash-lite, repeat 1: results

1. Student: I work Fridays after noon.
   - Model asks: Are you available for courses that span across Friday lunch or early afternoon, or do you need a hard stop strictly at 12:00 PM?
   - question, 2.1 s
2. Profile (afternoon): Mornings or afternoons are both fine, apart from my Friday job.
   - Model asks: Are you available for courses that span across Friday lunch or early afternoon, or do you need a hard stop strictly at 12:00 PM?
   - question, 0.9 s
3. Profile (afternoon): Mornings or afternoons are both fine, apart from my Friday job.
   - Read as: Student indicated flexibility for mornings or afternoons generally, but restricted Fridays due to work.
   - Model asks: Are you available for courses that span across Friday lunch or early afternoon, or do you need a hard stop strictly at 12:00 PM?
   - question, 1.1 s
4. Profile (afternoon): Mornings or afternoons are both fine, apart from my Friday job.
   - Model asks: Could you please clarify if you are available for courses that span across Friday lunch or early afternoon, or do you need a hard stop strictly at 12:00 PM?
   - question, 1.1 s
5. Profile (afternoon): Mornings or afternoons are both fine, apart from my Friday job.
   - Read as: User clarified the hard stop on Friday at 12:00 PM.
   - results, 5.8 s
6. Student: Actually, I only work until 2pm on Fridays.
   - Read as: CourseFit could verify fewer explanations against the course descriptions.
   - results, 4.2 s

| Rank | Course | Title | Hit | Explanation |
|---|---|---|---|---|
| 1 | INFO 1998 | First-year Team Projects |  | This course involves independent, team-based work, allowing for the flexible scheduling necessary to accommodate a Friday afternoon work commitment. |
| 2 | ORIE 6215 | AI for Computational Research |  | This course emphasizes research collaboration and project management, which typically provides the schedule flexibility needed to work around Friday afternoon commitments. |
| 3 | INFO 4730 | AI Innovation Lab |  | This is a project-based studio course where students manage their own project work, providing the necessary flexibility for a student with outside work commitments. |
| 4 | INFO 5731 | AI Innovation Lab |  | Similar to 375720-1, this project studio environment supports independent team schedules. |

#### anthropic/claude-sonnet-4.6, repeat 1: no_shortlist

1. Student: I work Fridays after noon.
   - Read as: Student works Friday afternoons; no classes should be scheduled on Fridays at or after 12:00 PM
   - Model asks: What level of courses are you looking for—introductory, intermediate, advanced, or a mix—and do you have any subject areas you're drawn to or requirements you need to fulfill?
   - question, 7.7 s
2. Profile (subject): Artificial intelligence and data. I want an introduction rather than an advanced course.
   - Read as: Student explicitly wants introductory-level courses in artificial intelligence and data, not advanced ones
   - Model asks: Are you looking for courses that fulfill any specific general education or degree requirements, or are you just exploring topics that interest you?
   - question, 5.4 s
3. Profile (interest): Artificial intelligence and data. I want an introduction rather than an advanced course.
   - Read as: Student confirmed interest in AI and data at an introductory level, not advanced.
   - Model asks: Are you looking for courses that fulfill any specific general education or degree requirements, or are you just exploring topics that interest you?
   - question, 2.9 s
4. Profile (interest): Artificial intelligence and data. I want an introduction rather than an advanced course.
   - Read as: Student explicitly wants introductory rather than advanced courses in AI and data
   - Model asks: Are you looking for courses that fulfill any specific general education or degree requirements, or are you just exploring topics that interest you?
   - question, 3.5 s
5. Profile (interest): Artificial intelligence and data. I want an introduction rather than an advanced course.
   - Read as: Student is interested in AI and data at an introductory level, not advanced courses
   - Model asks: Are you looking for courses that count toward a specific program, major, or certificate—or are you exploring freely without any formal requirements to fulfill?
   - question, 5.8 s
6. Profile (major): I'm a first-year student with a little programming experience.
   - Read as: Student is a first-year with some programming background — introductory AI and data courses are appropriate
   - Read as: Pending question about program/major requirements has not yet been answered
   - Model asks: Are you looking for courses that count toward a specific program, major, or certificate—or are you exploring freely without any formal requirements to fulfill?
   - question, 3.6 s
7. Profile (major): I'm a first-year student with a little programming experience.
   - Read as: Student is a first-year with some programming experience; introductory AI and data courses are most appropriate
   - Model asks: Are you looking for courses that count toward a specific program, major, or certificate—or are you exploring freely without any formal requirements to fulfill?
   - question, 3.1 s
8. Profile (major): I'm a first-year student with a little programming experience.
   - Read as: Student is a first-year with some programming background, suitable for introductory AI and data courses
   - Model asks: Are you looking for courses that count toward a specific program, major, or certificate—or are you exploring freely without any formal requirements to fulfill?
   - question, 3.4 s
9. Profile (major): I'm a first-year student with a little programming experience.
   - Read as: Student is a first-year with some programming experience; introductory AI and data courses are the focus.
   - Model asks: Are you looking for courses that count toward a specific program, major, or certificate—or are you exploring freely without any formal requirements to fulfill?
   - question, 3.3 s
10. Profile (major): I'm a first-year student with a little programming experience.
   - Model asks: Are you looking for courses that count toward a specific program, major, or certificate—or are you exploring freely without any formal requirements to fulfill?
   - question, 2.7 s

## Done when

- At least two models ran: yes (2)
- Zero constraint violations: yes
