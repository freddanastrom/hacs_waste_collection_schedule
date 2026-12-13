# EDP Future e-services (login)

Support for Swedish municipalities that publish waste collection dates only in their EDP Future e-services ("Mina sidor"), behind a login with customer number (kundnummer) and personal identity number (personnummer). Municipalities with a public address search are covered by [EDPEvent](/doc/source/edpevent_se.md) instead.

The source logs in, reads the next planned collection for every subscription (abonnemang) of the building and returns one date per waste type. New dates appear after each collection.

To keep the load on the municipality's service low, the portal is only contacted when a known collection date has passed, or at the latest once a week to pick up rescheduled dates. Other daily updates are answered from memory.

## Current supported service providers
<!--Begin of service section-->
- `nykoping`: Nyköpings kommun
<!--End of service section-->

## Configuration via configuration.yaml

```yaml
waste_collection_schedule:
  sources:
    - name: edpfuture_login_se
      args:
        customer_id: CUSTOMER_ID
        personal_id: PERSONAL_ID
        service_provider: SERVICE_PROVIDER
```

### Configuration Variables

**customer_id**  
*(integer) (required)*  
Customer number (kundnummer), found on your invoice.

**personal_id**  
*(string) (required)*  
Personal identity number (personnummer), 12 digits `YYYYMMDDXXXX`. Store it with `!secret` when using YAML.

**service_provider**  
*(string) (optional)*  
One of the preconfigured municipalities above.

**url**  
*(string) (optional)*  
Base URL of an EDP Future portal not listed above, e.g. `https://edpfutureweb.nykoping.se/FutureWebBasic`. Either `service_provider` or `url` must be given.

**building_id**  
*(integer) (optional)*  
Only needed when the customer has more than one building (anläggning). All buildings are fetched otherwise.

## Example

```yaml
waste_collection_schedule:
  sources:
    - name: edpfuture_login_se
      args:
        customer_id: !secret nykoping_customer_id
        personal_id: !secret nykoping_personal_id
        service_provider: nykoping
```

## How to get the source arguments

Use the same customer number and personal identity number as when logging in to the municipality's e-services, e.g. [Nyköping](https://edpfutureweb.nykoping.se/FutureWebBasic/EDPLogin/LogIn).
