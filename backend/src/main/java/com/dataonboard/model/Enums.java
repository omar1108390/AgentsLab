package com.dataonboard.model;

/** All status / type enums of the domain, kept together for readability. */
public final class Enums {

    private Enums() {
    }

    public enum SourceType { FILE, API }

    public enum SourceFormat { CSV, JSON }

    /** Lifecycle of a data source (see section 9.2 of the project document). */
    public enum SourceStatus { UPLOADED, QUEUED, ANALYZING, AWAITING_REVIEW, FAILED, APPROVED, REJECTED }

    public enum RunStatus { QUEUED, ANALYZING, DONE, FAILED }

    public enum ArtifactType { SCHEMA, SQL, CONFIG, DICTIONARY, REPORT, OTHER }

    public enum ReviewDecision { APPROVED, REJECTED }
}
