plugins {
    kotlin("jvm") version "2.3.0"
    application
}

group = "ocha.vis"
version = "1.0-SNAPSHOT"

repositories {
    mavenCentral()

    // Hosts third-party artifacts needed by Gephi, such as stax-utils:snapshot-20100402.
    maven(url = "https://raw.githubusercontent.com/gephi/gephi/mvn-thirdparty-repo/")
}

dependencies {
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.7.3")
    implementation("org.gephi:gephi-toolkit:0.10.1:all")
    testImplementation(kotlin("test"))
    testImplementation("io.kotest:kotest-runner-junit5:5.9.1")
    testImplementation("io.kotest:kotest-assertions-core:5.9.1")
}

kotlin {
    jvmToolchain(24)
}

tasks.test {
    useJUnitPlatform()
}

application {
    mainClass.set("presentation.MainKt")
}

tasks.named<JavaExec>("run") {
    // The shell pipeline passes each property as one argument, avoiding tokenization of a single --args string.
    if (project.hasProperty("transitionInputPath")) {
        val propertyNames = listOf(
            "transitionInputPath",
            "transitionOutputPath",
            "transitionMinOverlapCount",
            "transitionMinDirectionalInclusion",
            "transitionMinJaccard",
        )
        val values = propertyNames.associateWith { name ->
            requireNotNull(project.findProperty(name)?.toString()) { "-$name is required" }
        }
        val runArgs = mutableListOf(
                values.getValue("transitionInputPath"),
                values.getValue("transitionOutputPath"),
                "--min-overlap-count", values.getValue("transitionMinOverlapCount"),
                "--min-directional-inclusion", values.getValue("transitionMinDirectionalInclusion"),
                "--min-jaccard", values.getValue("transitionMinJaccard"),
        )
        project.findProperty("boneBudget")?.toString()?.let { runArgs.addAll(listOf("--bone-budget", it)) }
        project.findProperty("boneBoundaryPolicy")?.toString()?.let { runArgs.addAll(listOf("--bone-boundary-policy", it)) }
        setArgs(runArgs)
    }
}

tasks.register<JavaExec>("generateTransitionOnly") {
    group = "application"
    description = "Generate canonical community transitions without Bone or layout services."
    classpath = sourceSets["main"].runtimeClasspath
    mainClass.set("presentation.TransitionOnlyMainKt")
    if (project.hasProperty("transitionInputPath")) {
        val propertyNames = listOf(
            "transitionInputPath",
            "transitionOutputPath",
            "transitionMinOverlapCount",
            "transitionMinDirectionalInclusion",
            "transitionMinJaccard",
        )
        val values = propertyNames.associateWith { name ->
            requireNotNull(project.findProperty(name)?.toString()) { "-$name is required" }
        }
        setArgs(listOf(
            values.getValue("transitionInputPath"),
            values.getValue("transitionOutputPath"),
            "--min-overlap-count", values.getValue("transitionMinOverlapCount"),
            "--min-directional-inclusion", values.getValue("transitionMinDirectionalInclusion"),
            "--min-jaccard", values.getValue("transitionMinJaccard"),
        ))
    }
}

tasks.register<JavaExec>("exportBoneSelection") {
    group = "application"
    description = "Export production ExtractBoneService selections for C1 without invoking layout or optimisation."
    classpath = sourceSets["main"].runtimeClasspath
    mainClass.set("presentation.BoneSelectionExportMainKt")
    if (project.hasProperty("boneSelectionInputPath")) {
        val input = requireNotNull(project.findProperty("boneSelectionInputPath")?.toString())
        val output = requireNotNull(project.findProperty("boneSelectionOutputPath")?.toString())
        val args = mutableListOf(input, output)
        project.findProperty("boneSelectionBudgets")?.toString()?.let { args.addAll(listOf("--budgets", it)) }
        listOf("transitionMinOverlapCount" to "--min-overlap-count", "transitionMinDirectionalInclusion" to "--min-directional-inclusion", "transitionMinJaccard" to "--min-jaccard").forEach { (property, option) ->
            project.findProperty(property)?.toString()?.let { args.addAll(listOf(option, it)) }
        }
        setArgs(args)
    }
}

tasks.register<JavaExec>("exportCanonicalBoneSelection") {
    group = "application"
    description = "Call production ExtractBoneService from an existing canonical bundle without transition detection or layout."
    classpath = sourceSets["main"].runtimeClasspath
    mainClass.set("presentation.CanonicalBoneSelectionExportMainKt")
    if (project.hasProperty("canonicalBoneDirectory")) {
        val directory = requireNotNull(project.findProperty("canonicalBoneDirectory")?.toString())
        val output = requireNotNull(project.findProperty("boneSelectionOutputPath")?.toString())
        val args = mutableListOf(directory, output)
        project.findProperty("boneSelectionBudgets")?.toString()?.let { args.addAll(listOf("--budgets", it)) }
        setArgs(args)
    }
}
