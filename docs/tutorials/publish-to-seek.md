# Publish a pot trial to FAIRDOM-SEEK

In this tutorial you describe a small greenhouse trial and publish it to a FAIRDOM-SEEK server. You make a specification that SEEK can hold, record two barley plants, a leaf sample from each and the RNA extracted from the leaves, and push all of it to SEEK. One field takes only fixed values, and SEEK gets it as a *Controlled Vocabulary*. It takes about 45 minutes and needs the web interface (`metaseed ui`).

You need:

- a SEEK server with ISA-JSON compliance enabled, and a project on it that you are a member of;
- an API token for your SEEK account, which you make on your profile page in SEEK;
- someone with administrator rights on that SEEK, for one upload in step 4.

The trial has these records, each in SEEK's ISA model:

- an **Investigation**, *Pot trial 2026*, holding one **Study**, *Greenhouse pot trial*;
- two **Source** records, the plants `plant-01` and `plant-02`, one well watered and one under drought;
- two **Sample** records, the leaves `leaf-01` and `leaf-02`, each taken from one plant;
- an **Assay**, *Leaf RNA-seq*, with two **AssayMaterial** records, the RNA `rna-01` and `rna-02` extracted from the leaves.

## 1. Start from the SEEK-ready template

SEEK fixes the shape of the records it takes. The **SEEK-ready template (ISA)** has that shape, so a specification cloned from it uploads as it is. Click **Builder** in the top bar. Under **Clone Template**, find **SEEK-ready template (ISA)** and click **v5.0**.

![The SEEK-ready template on the Builder's start page](../images/tutorials/publish-to-seek/01-clone.png)

In the **Profile** tab on the left, fill in:

- **Name**: `pot-trial`
- **Version**: `1.0`
- **Display Name**: `Pot trial`

Click **Apply**.

## 2. Add the plants' genotype and watering

Click the **Source** box on the canvas. Under **Fields**, add two fields of type `string`: `genotype` and `watering`.

The watering is one of two treatments. Click the `watering` field to open it. Under **Constraints**, type the two values into **Allowed Values**, one per line:

```text
well-watered
drought
```

Click **Save Field**. A field with allowed values is a dropdown in the forms and tables, and SEEK gets the two values as a Controlled Vocabulary.

![Allowed Values of the watering field](../images/tutorials/publish-to-seek/02-watering.png)

Click **Save** in the toolbar. The message reads *Saved Pot trial 1.0*.

Leave the other fields as they are. Each says in its description whether SEEK requires it; renaming, retyping or removing one of those breaks the upload ([Authoring a SEEK-ready profile](../guides/seek-ready-profiles.md)).

## 3. Connect metaseed to SEEK

Click **Plugins** in the top bar. In the **FAIRDOM-SEEK** row, type the address of your SEEK into **SEEK URL** and your token into **API key**, and click **Save config**. Click **Check connection**. The row answers with the account the token belongs to and the number of projects it can see, such as *Connected as ...: 2 projects visible*, and lists them under **Project**. Choose your project and click **Save config** again.

![The FAIRDOM-SEEK row on the Plugins page](../images/tutorials/publish-to-seek/03-plugins.png)

Click **Open “FAIRDOM-SEEK” →** in the row.

## 4. Have the ISA Templates installed

SEEK builds the Sample Types of your sources, samples and materials from *ISA Templates*, and only an administrator can install them. On the **FAIRDOM-SEEK** page, choose **Pot trial** under **Profile** and **1.0** under **Version**.

Under **ISA Templates**, click **Download ISA Templates (.json)** and send the file to your SEEK administrator. They upload it under *Server admin → Enable/disable features → Add default Templates* and wait for SEEK's background job to finish.

Then click **Check SEEK** beside the download. It lists the four Templates of Pot trial 1.0 and reads *4 of 4 Templates installed on this SEEK*. SEEK installs them in a background job, so if it names fewer, click **Check SEEK** again after a moment.

![The four Templates installed](../images/tutorials/publish-to-seek/04-templates.png)

## 5. Set up the Controlled Vocabulary

Click **Set up Controlled Vocabularies** in step 1 of the page. It makes the vocabulary of the watering field on SEEK, and reuses any that is already there, so it is safe to click again. The answer names it: *CV: pot-trial Source.watering*.

![The model set up](../images/tutorials/publish-to-seek/05-vocabulary.png)

## 6. Record the trial

Click **Datasets** in the top bar, then **+ New Dataset**. Click **Start v1.0** under **Pot trial**, type the name `pot-trial-2026` and click **Create dataset**.

The form of the Investigation opens. Type the title `Pot trial 2026` and click **Create**. Under **Related Entities**, click **+ Add** beside **Studies**, type the title `Greenhouse pot trial` into the row, and click **Save** under the Investigation's fields: a row is stored with its record's **Save**. Then click the row's **Edit** to open the Study.

In the Study's form, click **+ Add** beside **Sources** twice and fill in the rows. The watering is a dropdown:

| Source name | Organism | Genotype | Watering |
|---|---|---|---|
| `plant-01` | `Hordeum vulgare` | `Golden Promise` | well-watered |
| `plant-02` | `Hordeum vulgare` | `Golden Promise` | drought |

![The two plants](../images/tutorials/publish-to-seek/06-sources.png)

Click **+ Add** beside **Samples** twice. In **Input**, start typing the plant's name: the plants are offered as you type. Choose one with the arrow keys and Enter, or type the whole name and press Tab.

| Sample name | Input | Protocol | Organism part |
|---|---|---|---|
| `leaf-01` | `plant-01` | `Leaf disc punch, 4 mm` | `leaf` |
| `leaf-02` | `plant-02` | `Leaf disc punch, 4 mm` | `leaf` |

Click **+ Add** beside **Assays**. Type the title `Leaf RNA-seq`, choose `EXP` as **Assay class**, and type the assay type as its address in SEEK's JERM ontology: `http://jermontology.org/ontology/JERMOntology#Transcriptomics`.

Click **Save** under the Study's fields. The answer appears below the button: *Saved Study: Greenhouse pot trial*.

Click the assay row's **Edit**. Click **+ Add** beside **Assay materials** twice and fill in the rows, choosing the leaves in **Input**:

| Material name | Input |
|---|---|
| `rna-01` | `leaf-01` |
| `rna-02` | `leaf-02` |

![Choosing a leaf as the RNA's input](../images/tutorials/publish-to-seek/07-materials.png)

Click **Save**. The material's protocol is the assay that produced it; the push sends the assay's title for it.

## 7. Push the trial to SEEK

Click **FAIRDOM-SEEK →** in the dataset's toolbar. In **2 · Push a dataset into SEEK**, check the project and click **Sync to SEEK**. A bar shows how many records are placed; each is a request to SEEK. When it finishes, the result lists what the push created: 1 investigation, 1 study, 1 assay and 6 samples, and the assay stream and the Sample Type SEEK needs to hold them. It links to the Investigation on SEEK.

![The push's result](../images/tutorials/publish-to-seek/08-pushed.png)

Open the link to see the Investigation on SEEK, with its Study and Assay. Each leaf names the plant it came from and each RNA the leaf, and the watering holds a value of the vocabulary.

Click **Sync to SEEK** again. A second push finds what the first created by its title and reuses it: it reads *Created 0 resources in SEEK, 9 already on SEEK*. A reused record is left as it is on SEEK, not updated ([Sync the dataset to SEEK](../guides/seek-export.md#2-sync-the-dataset-to-seek)).

## 8. Change the specification later

SEEK keeps an installed Template when the same file is uploaded again, so a changed specification goes to SEEK as a new version. Say you also want to record each pot's volume.

Click **Builder**. It opens Pot trial 1.0 as you saved it; after metaseed was restarted it opens on its start page instead, where you click **Edit v1.0** beside Pot trial under **Your Specifications**. Add a field `pot_volume` of type `string` to the Source, set **Version** to `1.1` in the **Profile** tab, click **Apply** and then **Save**: *Saved Pot trial 1.1*.

Click **Datasets** and open `pot-trial-2026`. Its toolbar offers **Upgrade to v1.1**. The dialog says what the upgrade changes before anything is written: values that 1.1 has no field for are dropped, and records that would fail its checks are named. Version 1.1 only adds a field, so it reads *Every value has a field in Pot trial 1.1, and every record passes its checks.* Click **Upgrade**: *Upgraded pot-trial-2026 to Pot trial 1.1*.

![Upgrading the dataset to 1.1](../images/tutorials/publish-to-seek/09-upgrade.png)

The page lists the dataset's records. Click the Study, *Greenhouse pot trial*, fill in the pot volumes in the Sources table and click **Save**. Then click **FAIRDOM-SEEK →**, choose version **1.1**, have its ISA Templates installed as in step 4, and click **Set up Controlled Vocabularies** as in step 5.

Push as in step 7. On SEEK, the plants are in the Sample Type built from the 1.0 Templates, which has no pot volume, and a push does not change a record already on SEEK. The result says so: it names each plant with the value that differs, *pot_volume: None there, '5 L' here*, sends neither plant, and lists the leaves and RNA made from them under *Not created*: *Created 0 resources in SEEK, 3 already on SEEK, but 6 entities were not uploaded.*

A trial pushed under 1.0 stays on SEEK as 1.0. To publish it under 1.1, give it an Investigation of its own: click **Datasets**, open `pot-trial-2026`, click the Investigation, *Pot trial 2026*, in the list of its records, change its title to `Pot trial 2026 (1.1)` and click **Save**. Push again. SEEK gets a second Investigation, with its Study, Assay and samples built from the 1.1 Templates and the pot volumes in them. Delete the first one in SEEK if you no longer need it.

## See also

- [Sync the dataset to SEEK](../guides/seek-export.md#2-sync-the-dataset-to-seek): what a push sends, and what it reports.
- [Authoring a SEEK-ready profile](../guides/seek-ready-profiles.md): the shape SEEK requires, field by field.
- [Build your own standard, then use it](your-own-standard.md): the Builder's rules, from the start.
