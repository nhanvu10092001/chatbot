field_mapping = {
        # Applicant
        ("Applicant", "name"): "ApplicantName",
        ("Applicant", "postal_code"): "ApplicantPostalCode",
        ("Applicant", "phone_number"): "ApplicantPhoneNumbers",
        ("Applicant", "address"): "ApplicantAddress",
        ("Applicant", "name_katakana"): "ApplicantNameByKatakana",
 
        # Representative
        ("Representative", "degree"): "RepresentativeDegree",
        ("Representative", "full_name"): "RepresentativeFullName",
        ("Representative", "office_name"): "RepresentativeArchitectOfficeName",
        ("Representative", "postal_code"): "RepresentativePostalCode",
        ("Representative", "address"): "RepresentativeAddress",
        ("Representative", "phone_number"): "RepresentativePhoneNumber",
        ("Representative", "registration_number"): "RepresentativeRegistrationNumber",
        ("Representative", "provincial_registration_number"): "RepresentativeProvincialRegistrationNumber",
 
        # ConstructionSupervisor
        ("ConstructionSupervisor", "degree"): "ConstructionSupervisorDegree",
        ("ConstructionSupervisor", "full_name"): "ConstructionSupervisorFullName",
        ("ConstructionSupervisor", "office_name"): "ConstructionSupervisorArchitectOfficeName",
        ("ConstructionSupervisor", "postal_code"): "ConstructionSupervisorPostalCode",
        ("ConstructionSupervisor", "address"): "ConstructionSupervisorAddress",
        ("ConstructionSupervisor", "phone_number"): "ConstructionSupervisorPhoneNumber",
        ("ConstructionSupervisor", "design_documents"): "ConstructionSupervisorDesignDocuments",
        ("ConstructionSupervisor", "registration_number"): "ConstructionSupervisorRegistrationNumber",
        ("ConstructionSupervisor", "provincial_registration_number"): "ConstructionSupervisorProvincialRegistrationNumber",
 
        # ConstructionWorker
        ("ConstructionWorker", "full_name"): "ConstructionWorkerFullName",
        ("ConstructionWorker", "office_name"): "ConstructionWorkerOfficeName",
        ("ConstructionWorker", "postal_code"): "ConstructionWorkerPostalCode",
        ("ConstructionWorker", "address"): "ConstructionWorkerAddress",
        ("ConstructionWorker", "phone_number"): "ConstructionWorkerPhoneNumber",
 
        # TypeOfConstruction
        ("TypeOfConstruction", "classification_article_10"): "ClassificationOfConstructionBasedOnArticle10",
 
        # ConstructionInfo
        ("ConstructionInfo", "place_lot_number"): "PlacenameLotnumber",
        ("ConstructionInfo", "start_date"): "ConstructionStartDate",
        ("ConstructionInfo", "expected_completion_date"): "ExpectedCompletionDateOfConstruction",
        ("ConstructionInfo", "specific_process"): "SpecificProcess",
 
        # Top-level fields
        ("document_number",): "DocumentNumbers",
    }