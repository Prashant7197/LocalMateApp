"""Create the transactional accommodation marketplace."""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    statements = """
    CREATE TABLE accommodation_categories (
      id uuid PRIMARY KEY, slug varchar(80) NOT NULL UNIQUE, name varchar(120) NOT NULL,
      active boolean NOT NULL DEFAULT true, sort_order integer NOT NULL DEFAULT 0
    );
    CREATE INDEX ix_accommodation_categories_slug ON accommodation_categories(slug);
    CREATE INDEX ix_accommodation_categories_active ON accommodation_categories(active);
    INSERT INTO accommodation_categories(id,slug,name,sort_order) VALUES
      (gen_random_uuid(),'hotel','Hotel',10),(gen_random_uuid(),'hostel','Hostel',20),
      (gen_random_uuid(),'homestay','Homestay',30),(gen_random_uuid(),'guest-house','Guest house',40),
      (gen_random_uuid(),'resort','Resort',50),(gen_random_uuid(),'apartment','Apartment',60),
      (gen_random_uuid(),'villa','Villa',70),(gen_random_uuid(),'farm-stay','Farm stay',80),
      (gen_random_uuid(),'campsite','Campsite',90),(gen_random_uuid(),'glamping','Glamping',100),
      (gen_random_uuid(),'tree-house','Tree house',110),(gen_random_uuid(),'houseboat','Houseboat',120);

    CREATE TABLE property_owner_profiles (
      id uuid PRIMARY KEY, user_id uuid NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
      legal_name varchar(200) NOT NULL, business_name varchar(200), phone varchar(40) NOT NULL,
      tax_identifier varchar(100), verification_state varchar(24) NOT NULL DEFAULT 'draft',
      submitted_at timestamptz, reviewed_at timestamptz, created_at timestamptz NOT NULL, updated_at timestamptz NOT NULL
    );
    CREATE INDEX ix_property_owner_profiles_user_id ON property_owner_profiles(user_id);
    CREATE INDEX ix_property_owner_profiles_verification_state ON property_owner_profiles(verification_state);

    CREATE TABLE properties (
      id uuid PRIMARY KEY, owner_id uuid NOT NULL REFERENCES property_owner_profiles(id) ON DELETE CASCADE,
      destination_id uuid NOT NULL REFERENCES destinations(id) ON DELETE RESTRICT,
      category_id uuid NOT NULL REFERENCES accommodation_categories(id) ON DELETE RESTRICT,
      name varchar(200) NOT NULL, slug varchar(240) NOT NULL UNIQUE, description text NOT NULL,
      address_line1 varchar(240) NOT NULL, address_line2 varchar(240), locality varchar(160) NOT NULL,
      region varchar(160) NOT NULL, postal_code varchar(30) NOT NULL, country_code varchar(2) NOT NULL,
      coordinates geography(POINT,4326) NOT NULL, timezone varchar(64) NOT NULL,
      state varchar(30) NOT NULL DEFAULT 'draft', amenities_json text NOT NULL DEFAULT '[]',
      policies text NOT NULL DEFAULT '', house_rules text NOT NULL DEFAULT '', cancellation_policy text NOT NULL DEFAULT '',
      minimum_stay integer NOT NULL DEFAULT 1, maximum_stay integer NOT NULL DEFAULT 30,
      check_in_from time NOT NULL, check_in_until time NOT NULL, check_out_until time NOT NULL,
      rating numeric(3,2) NOT NULL DEFAULT 0, created_at timestamptz NOT NULL, updated_at timestamptz NOT NULL,
      CONSTRAINT ck_property_stay_limits CHECK (minimum_stay >= 1 AND maximum_stay >= minimum_stay),
      CONSTRAINT ck_property_rating CHECK (rating BETWEEN 0 AND 5),
      CONSTRAINT ck_property_checkin CHECK (check_in_from < check_in_until)
    );
    CREATE INDEX ix_properties_owner_id ON properties(owner_id); CREATE INDEX ix_properties_destination_id ON properties(destination_id);
    CREATE INDEX ix_properties_category_id ON properties(category_id); CREATE INDEX ix_properties_name ON properties(name);
    CREATE INDEX ix_properties_slug ON properties(slug); CREATE INDEX ix_properties_country_code ON properties(country_code);
    CREATE INDEX ix_properties_state ON properties(state); CREATE INDEX ix_properties_rating ON properties(rating);
    CREATE INDEX ix_properties_coordinates ON properties USING gist(coordinates);
    CREATE INDEX ix_properties_text_search ON properties USING gin(to_tsvector('simple',coalesce(name,'')||' '||coalesce(description,'')||' '||coalesce(locality,'')));

    CREATE TABLE property_media (
      id uuid PRIMARY KEY, property_id uuid NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
      media_type varchar(20) NOT NULL, url varchar(1000) NOT NULL, alt_text varchar(240) NOT NULL,
      attribution varchar(500), sort_order integer NOT NULL DEFAULT 0, UNIQUE(property_id,sort_order)
    ); CREATE INDEX ix_property_media_property_id ON property_media(property_id);

    CREATE TABLE property_inventory_units (
      id uuid PRIMARY KEY, property_id uuid NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
      name varchar(160) NOT NULL, inventory_type varchar(30) NOT NULL, quantity integer NOT NULL,
      adult_capacity integer NOT NULL, child_capacity integer NOT NULL DEFAULT 0,
      bed_configuration_json text NOT NULL DEFAULT '[]', amenities_json text NOT NULL DEFAULT '[]', active boolean NOT NULL DEFAULT true,
      CONSTRAINT ck_inventory_quantity CHECK(quantity >= 1),
      CONSTRAINT ck_inventory_occupancy CHECK(adult_capacity >= 1 AND child_capacity >= 0)
    ); CREATE INDEX ix_property_inventory_units_property_id ON property_inventory_units(property_id);
    CREATE INDEX ix_property_inventory_units_inventory_type ON property_inventory_units(inventory_type);
    CREATE INDEX ix_property_inventory_units_active ON property_inventory_units(active);

    CREATE TABLE property_recurring_availability (
      id uuid PRIMARY KEY, inventory_unit_id uuid NOT NULL REFERENCES property_inventory_units(id) ON DELETE CASCADE,
      weekday integer NOT NULL, available_quantity integer NOT NULL, UNIQUE(inventory_unit_id,weekday),
      CONSTRAINT ck_property_availability_weekday CHECK(weekday BETWEEN 0 AND 6),
      CONSTRAINT ck_property_recurring_quantity CHECK(available_quantity >= 0)
    ); CREATE INDEX ix_property_recurring_availability_inventory_unit_id ON property_recurring_availability(inventory_unit_id);

    CREATE TABLE property_inventory_calendar (
      id uuid PRIMARY KEY, inventory_unit_id uuid NOT NULL REFERENCES property_inventory_units(id) ON DELETE CASCADE,
      stay_date date NOT NULL, available_quantity integer NOT NULL, reserved_quantity integer NOT NULL DEFAULT 0,
      closed boolean NOT NULL DEFAULT false, UNIQUE(inventory_unit_id,stay_date),
      CONSTRAINT ck_property_calendar_capacity CHECK(available_quantity >= 0 AND reserved_quantity >= 0 AND reserved_quantity <= available_quantity)
    ); CREATE INDEX ix_property_inventory_calendar_inventory_unit_id ON property_inventory_calendar(inventory_unit_id);
    CREATE INDEX ix_property_inventory_calendar_stay_date ON property_inventory_calendar(stay_date);

    CREATE TABLE property_pricing_rules (
      id uuid PRIMARY KEY, inventory_unit_id uuid NOT NULL REFERENCES property_inventory_units(id) ON DELETE CASCADE,
      kind varchar(24) NOT NULL, amount numeric(12,2) NOT NULL, currency varchar(3) NOT NULL,
      starts_on date, ends_on date, weekdays_json text NOT NULL DEFAULT '[]', minimum_stay integer,
      maximum_stay integer, priority integer NOT NULL DEFAULT 0, active boolean NOT NULL DEFAULT true,
      CONSTRAINT ck_property_price_amount CHECK(amount >= 0), CONSTRAINT ck_property_price_priority CHECK(priority >= 0),
      CONSTRAINT ck_property_price_dates CHECK(starts_on IS NULL OR ends_on IS NULL OR starts_on <= ends_on),
      CONSTRAINT ck_property_price_stay CHECK(minimum_stay IS NULL OR maximum_stay IS NULL OR minimum_stay <= maximum_stay)
    ); CREATE INDEX ix_property_pricing_rules_inventory_unit_id ON property_pricing_rules(inventory_unit_id);
    CREATE INDEX ix_property_pricing_rules_kind ON property_pricing_rules(kind);

    CREATE TABLE property_fees (
      id uuid PRIMARY KEY, property_id uuid NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
      name varchar(100) NOT NULL, fee_type varchar(20) NOT NULL, amount numeric(12,2) NOT NULL DEFAULT 0,
      basis_points integer NOT NULL DEFAULT 0, currency varchar(3) NOT NULL, included boolean NOT NULL DEFAULT false,
      CONSTRAINT ck_property_fee_value CHECK(amount >= 0 AND basis_points BETWEEN 0 AND 10000),
      CONSTRAINT ck_property_fee_one_value CHECK((amount > 0) <> (basis_points > 0))
    ); CREATE INDEX ix_property_fees_property_id ON property_fees(property_id);

    CREATE TABLE property_reservations (
      id uuid PRIMARY KEY, traveller_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
      property_id uuid NOT NULL REFERENCES properties(id) ON DELETE RESTRICT,
      inventory_unit_id uuid NOT NULL REFERENCES property_inventory_units(id) ON DELETE RESTRICT,
      check_in date NOT NULL, check_out date NOT NULL, quantity integer NOT NULL, adults integer NOT NULL,
      children integer NOT NULL, status varchar(30) NOT NULL, subtotal numeric(12,2) NOT NULL,
      taxes numeric(12,2) NOT NULL, platform_fees numeric(12,2) NOT NULL, total numeric(12,2) NOT NULL,
      currency varchar(3) NOT NULL, created_at timestamptz NOT NULL,
      CONSTRAINT ck_property_reservation_dates CHECK(check_in < check_out),
      CONSTRAINT ck_property_reservation_party CHECK(quantity >= 1 AND adults >= 1 AND children >= 0),
      CONSTRAINT ck_property_reservation_money CHECK(subtotal >= 0 AND taxes >= 0 AND platform_fees >= 0 AND total >= 0)
    ); CREATE INDEX ix_property_reservations_traveller_id ON property_reservations(traveller_id);
    CREATE INDEX ix_property_reservations_property_id ON property_reservations(property_id);
    CREATE INDEX ix_property_reservations_inventory_unit_id ON property_reservations(inventory_unit_id);
    CREATE INDEX ix_property_reservations_check_in ON property_reservations(check_in);
    CREATE INDEX ix_property_reservations_check_out ON property_reservations(check_out);
    CREATE INDEX ix_property_reservations_status ON property_reservations(status);

    CREATE TABLE saved_properties (
      id uuid PRIMARY KEY, user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      property_id uuid NOT NULL REFERENCES properties(id) ON DELETE CASCADE, saved_at timestamptz NOT NULL,
      UNIQUE(user_id,property_id)
    ); CREATE INDEX ix_saved_properties_user_id ON saved_properties(user_id); CREATE INDEX ix_saved_properties_property_id ON saved_properties(property_id);

    CREATE TABLE external_property_mappings (
      id uuid PRIMARY KEY, property_id uuid NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
      provider varchar(40) NOT NULL, provider_property_id varchar(500) NOT NULL,
      sync_enabled boolean NOT NULL DEFAULT true, last_synced_at timestamptz,
      UNIQUE(provider,provider_property_id), UNIQUE(property_id,provider)
    ); CREATE INDEX ix_external_property_mappings_property_id ON external_property_mappings(property_id);

    CREATE TABLE property_moderation (
      id uuid PRIMARY KEY, property_id uuid NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
      reviewer_id uuid NOT NULL REFERENCES users(id) ON DELETE RESTRICT, decision varchar(30) NOT NULL,
      notes text, created_at timestamptz NOT NULL
    ); CREATE INDEX ix_property_moderation_property_id ON property_moderation(property_id);
    CREATE INDEX ix_property_moderation_reviewer_id ON property_moderation(reviewer_id);
    """
    for statement in statements.split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade() -> None:
    for table in (
        "property_moderation", "external_property_mappings", "saved_properties",
        "property_reservations", "property_fees", "property_pricing_rules",
        "property_inventory_calendar", "property_recurring_availability",
        "property_inventory_units", "property_media", "properties",
        "property_owner_profiles", "accommodation_categories",
    ):
        op.drop_table(table)
