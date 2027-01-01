# Build your own standard, then use it

In this tutorial you make a small metadata standard for a soil survey, give it one rule of each kind the Builder offers, and then record a survey with it. You will see each rule catch a mistake. It takes about half an hour and needs only the web interface (`metaseed ui`).

The standard describes two kinds of record:

- a **Survey**, with a title, a start date, an end date and its samples;
- a **Sample** taken during the survey, with an ID, a latitude, a longitude, a depth in centimetres, the sampling method and, for a repeat sample, the ID of the sample it repeats.

Metaseed calls a standard a *specification*, and each kind of record in it an *entity*. You build a specification in the **Builder**.

## 1. Start a new specification

Click **Builder** in the top bar, then **Start from Scratch**.

![The Builder's start page](../images/tutorials/your-own-standard/01-start.png)

## 2. Name it

The **Profile** tab on the left holds the specification's name and version. Fill in:

- **Name**: `soil-survey`
- **Version**: `1.0`
- **Display Name**: `Soil Survey`
- **Description**: `Soil samples taken during a field survey.`

Click **Apply**.

![The Profile tab filled in](../images/tutorials/your-own-standard/02-profile.png)

## 3. Add the Survey

Click **New Entity**, type `Survey` and click **Add Entity**. The Survey appears as a box on the canvas. The first entity you add is the *root*: every other record will sit under it.

## 4. Give the Survey its fields

Click the Survey box. A panel opens on the right. At the bottom, under **Fields**, type a field name, choose its type and click **+**. Add three fields:

| Name | Type |
|---|---|
| `title` | string |
| `start_date` | date |
| `end_date` | date |

Every survey needs a title. Click the `title` row to open it, tick **Required** and click **Save Field**.

![The Survey with its three fields](../images/tutorials/your-own-standard/03-survey.png)

## 5. Add the Sample

Click **New Entity** again and add `Sample`. Click the Sample box and add six fields:

| Name | Type |
|---|---|
| `sample_id` | string |
| `latitude` | float |
| `longitude` | float |
| `depth_cm` | integer |
| `method` | string |
| `repeat_of` | string |

Two of them need a setting:

- Open `sample_id`, tick **Identifier** and click **Save Field**. Metaseed then names each sample by its ID, for example in validation messages.
- Open `depth_cm`, enter `0` under **Minimum** and click **Save Field**. A depth below zero is then refused.

## 6. Put the samples in the survey

A survey holds a list of samples. Click the Survey box and add a field `samples` of type **list**. Open it, type `Sample` under **Items/Target Entity** and click **Save Field**. An arrow from Survey to Sample shows the link.

![The Survey holds a list of Samples](../images/tutorials/your-own-standard/04-samples.png)

## 7. Add the rules

A field setting such as **Required** or **Minimum** looks at one value. A rule looks at several values together, or at several records. Open the **Rules** tab on the left. For each rule below, type its name, click **+ Add**, fill in the dialog that opens and click **Save Rule**. Every rule gets an **Applies To** (the entity it checks) and a **Custom Error Message** (what you will see when it fails).

| Name | Rule Type | Applies To | Settings | Custom Error Message |
|---|---|---|---|---|
| `dates_in_order` | Date Range | `Survey` | **Start Field** `start_date`, **End Field** `end_date` | The survey ends before it starts. |
| `has_a_date` | Auto-detect from fields | `Survey` | **Condition** `start_date OR end_date` | Give at least one of the dates. |
| `at_least_one_sample` | List Cardinality | `Survey` | **Field** `samples`, **Min Items** `1` | A survey needs at least one sample. |
| `coordinates_together` | Coordinate Pair | `Sample` | **Latitude Field** `latitude`, **Longitude Field** `longitude` | Give both latitude and longitude, or neither. |
| `unique_sample_ids` | Uniqueness | `Sample` | **Field** `sample_id`, **Unique Within** Parent | Two samples in this survey share an ID. |
| `core_needs_depth` | Conditional (A OR B, A AND B) | `Sample` | **Require these fields** `depth_cm`; click **Add condition** and set it to `method` `==` `core` | A core sample needs its depth. |
| `repeat_names_a_sample` | Reference Integrity | `Sample` | **Field** `repeat_of`, **Reference** `Sample.sample_id` | A repeat must name a sample of this dataset. |

What each rule checks:

- **Date Range**: the start may not come after the end.
- **Auto-detect from fields**: Metaseed works out the kind of rule from what you fill in. A condition with `OR` means at least one of the fields needs a value; with `AND`, all of them.
- **List Cardinality**: how few and how many items a list may hold.
- **Coordinate Pair**: a latitude and a longitude come together, or not at all.
- **Uniqueness**: no two records share a value. **Parent** means within the same survey; **Global** means in the whole dataset.
- **Conditional (A OR B, A AND B)**: some fields are needed only when another field holds a given value.
- **Reference Integrity**: a value must be the ID of a record that exists.

![The date rule in its dialog](../images/tutorials/your-own-standard/05-date-rule.png)

When you are done, the tab lists all seven rules.

## 8. Save the specification

Click **Save** in the toolbar. A message says *Saved Soil Survey 1.0*, and the star after the name at the top goes away: nothing is left unsaved.

![The finished specification, saved](../images/tutorials/your-own-standard/06-saved.png)

Add your rules before you record data. Once a dataset uses version 1.0, a new rule could make that dataset's records fail, so **Save** asks you to save the change as a new version, `2.0`, instead.

## 9. Make a dataset with it

Click **Datasets** in the top bar, then **+ New Dataset**. Your standard is listed with the others, as **Soil Survey**. Click its **Start v1.0**.

![Soil Survey among the standards](../images/tutorials/your-own-standard/07-new-dataset.png)

Type a name, `north-field-2026`, and click **Create dataset**. The dataset opens with a form for its first survey.

## 10. Record the survey

Type the title `North field soil survey` and click **Validate** under the form. Two rules answer: `has_a_date`, because the survey has no dates, and `at_least_one_sample`, because it has no samples yet. You add the samples in step 11.

Open **Optional Fields** and enter a start date of 10 June 2026 and an end date of 1 June 2026, so the survey ends before it starts. Click **Validate** again. Now `dates_in_order` answers as well. The result lists each field under its label, with the checks it passed (✓) and the ones it failed (✗), and the form marks the fields with a failed check: now the end date.

![The date rule catches the mistake](../images/tutorials/your-own-standard/08-date-rule-fires.png)

Change the end date to 20 June 2026 and click **Create**. **Validate** in the bar at the top checks the whole dataset. It reports `at_least_one_sample` until you add the samples.

## 11. Add samples with mistakes

Under **Related Entities**, click **+ Add** beside **Samples** three times, and fill in the rows:

| Sample ID | Latitude | Longitude | Depth cm | Method | Repeat of |
|---|---|---|---|---|---|
| `S1` | `52.1` | | `5` | `auger` | |
| `S1` | `52.2` | `4.4` | | `core` | |
| `S3` | `52.3` | `4.5` | `10` | `auger` | `S9` |

Each row breaks a rule. The first sample has no longitude, the second reuses the ID `S1` and is a core without a depth, and the third repeats a sample `S9` that does not exist. Click **Save**, then **Validate** in the top bar. The panel lists every broken rule with your message.

A rule does not stop a save: the samples above are saved, and **Validate** reports them until they are corrected. A field setting does. A row with a value its field refuses, such as a depth of `-5` under the minimum of 0, stays in the table without being saved, and the message after **Save** names it, for example *Not saved: Sample S1: Depth cm: Input should be greater than or equal to 0*. Correct the value and click **Save** again.

![Four rules answer at once](../images/tutorials/your-own-standard/09-sample-rules-fire.png)

## 12. Fix them

Change the rows:

- first row: longitude `4.4`;
- second row: sample ID `S2`, depth `30`;
- third row: repeat of `S1`.

Click **Save** and **Validate** again. Every record is now valid.

![Every record is valid](../images/tutorials/your-own-standard/10-valid.png)

## What next

- The [Spec Builder guide](../guides/spec-builder.md) describes every field setting and every rule type.
- To change the standard later, open it under **Your Specifications** on the Builder's start page, raise its version and save it again; see *Save* in that guide for which part of the version to raise.
