import json
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field
from agent.llm import get_llm
from agent.log import log_event
from agent.state import AgentState
from agent import config

SYSTEM_PROMPT = """Visit the provided website and fetch the business-for-sale listings from the page.
Do not invent information.
The URL will be provided by the user.
"""

URLS = [
        # "https://www.blueridgebrokerage.com/businesses-for-sale/",
        # "https://dealstream.com/north-carolina/wake-county-businesses-for-sale",
        # "https://www.empirebizbroker.com/businesses-for-sale",
        # "https://enlign.com/listings/",
        # "https://thetriangle.fcbb.com/businesses-for-sale?sort=FeaturedLocalBusinesses",
        # "https://gabb.org/businesses-for-sale",
        # "https://murphybusiness.com/business-brokerage/view-our-listings/",
        # "https://quietlight.com/listings/",
        # "https://rbbnc.com/current-listings/",
        # "https://www.sunbeltnetwork.com/raleigh-nc/buy-a-business/listings/",
        # "https://synergybb.com/businesses-for-sale-2/",
        # "https://www.thedealfirm.com/businesses-for-sale/",
        # "https://www.vikingmergers.com/buying-a-business/",
        # "https://vrbiztriangle.com/home/businesses-for-sale-raleigh/",
        # "https://www.ninbb.com/search_results",
        # "https://bristolgrouponline.com/businesses-for-sale/",

        'https://www.tworld.com/buy-a-business/business-listing-search?listing='
        '{"country":{"value":4,"name":"United%20States"},"sort":{"value":"-c_listing_price__c",'
        '"name":"Price%20%28%24%24%24%20to%20%24%29"%7D%7D'

]

class FoundListing(BaseModel):


    title: str = Field(
        min_length=3, max_length=1000,
        description="Exact title of the business-for-sale listing as displayed on the website."
    )

    listing_url: str | None = Field(
        default=None,
        description="Direct URL to the individual business listing page. Null if unavailable."
    )

    status: str | None = Field(
        default=None,
        description="Current availability status of the listing, such as Active, Sale Pending, Under Contract, or Sold."
                    "Default to Active unless otherwise specified."
    )

    asking_price: int | None = Field(
        default=None,
        description=(
            "The advertised asking price in USD as an integer. "
            "Exclude currency symbols and commas. "
            "Return null if the price is unavailable or ambiguous. "
            "Return minimum price if a range, or subject to additional purchase costs."
        )
    )


class FoundListings(BaseModel):
    listings: list[FoundListing] = Field(
        description="All business-for-sale listings extracted from the website. Include only information supported by the retrieved page content."
    )

API_URLS = {
    "https://api.fcbb.com/Fcbb/GetListings": "https://api.fcbb.com/Fcbb/GetListings",
    "https://bristolgrouponline.com/businesses-for-sale/": "https://crm.tupelosmb.com/api/public/listings?organizationId=cma5x9m7b00000u91riu4sc13&take=10"
}

API_HEADERS = {
    "https://api.fcbb.com/Fcbb/GetListings": {
        "Content-Type": "application/json",
        "Accept": "*/*",
        "Application_api_key": "fcbb.web.api.token1",
        "Origin": "https://thetriangle.fcbb.com",
        "Referer": "https://thetriangle.fcbb.com/",
        "website_external_id": "278",
        "website_reference_id": "278"
    },
    "https://crm.tupelosmb.com/api/public/listings?organizationId=cma5x9m7b00000u91riu4sc13&take=10": {
        "Content-Type": "application/json",
        "Accept": "*/*",
        "Origin": "https://bristolgrouponline.com",
        "Referer": "https://bristolgrouponline.com/",
    }
}

API_PAYLOADS = {
    "https://api.fcbb.com/Fcbb/GetListings": {
        "location": None,
        "sort": "FeaturedLocalBusinesses",
        "keyword": None,
        "pricefrom": "",
        "priceto": "",
        "choicetodisplay": "",
        "selleractive": "",
        "assetsale": "",
        "pagesize": "10",
        "page": None,
        "category": [""],
        "enableGrouping": False
    },
    "https://crm.tupelosmb.com/api/public/listings?organizationId=cma5x9m7b00000u91riu4sc13&take=10": {
        "organizationId": "cma5x9m7b00000u91riu4sc13",
        "take": 10
    }
}

def javascript_request_api(page_url: str):

    import requests
    from urllib.parse import urljoin

    url = API_URLS[page_url]
    headers = API_HEADERS[url]
    payload = API_PAYLOADS[url]

    response = requests.post(
        url,
        json=payload,
        headers=headers,
        timeout=30
    )

    response.raise_for_status()
    print("Results: ", response.json())

    data = response.json()

    if url == "https://api.fcbb.com/Fcbb/GetListings":

        base_url = "https://thetriangle.fcbb.com/listing-property"
        for item in data["Items"]:
            print(item)
            if item.get("ListingUrl"):
                print("here 1")
                item["ListingUrl"] = urljoin(
                    base_url,
                    item["ListingUrl"]
            )
        data['listings'] = data.pop('Items')

    elif url == "https://crm.tupelosmb.com/api/public/listings?organizationId=cma5x9m7b00000u91riu4sc13&take=10":

        base_url = "https://bristolgrouponline.com/businesses-for-sale/?listingId="
        for listing in data['listings']:
            listing['url'] = base_url + listing['id']

    return data


def scrape_node(state: AgentState) -> dict:
    run_id = state["run_id"]

    # Initialize Claude.
    try:
        llm = get_llm()
    except Exception as exc:
        log_event(
            run_id,
            "scrape",
            "init_failed",
            error=str(exc)
        )
        raise RuntimeError(
            "Could not initialize the scraping LLM"
        ) from exc

    # Bind tools
    try:
        fetcher = llm.bind_tools([
            {"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": 3}
        ])
        fetched = {}
        print("Fetcher loaded")
        for url in URLS:
            fetched[url] = fetcher.invoke([
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(
                content=url
            )])
            print("Retrieved: ", fetched[url])
    except Exception as e:
        log_event(
            run_id,
            "scrape",
            "binding_failed",
            error=str(e)
        )
        raise RuntimeError(
            "Model tool binding fetch failed"
        ) from e

    # Structured output
    try:
        valid_listings = []
        for url in fetched:
            fetched_result = fetched[url]
            response = llm.with_structured_output(
                FoundListings,
                method="json_schema",
                include_raw=True
            ).invoke([
                HumanMessage(
                    content=f"Extract structured data JSON from the fetched webpage: {fetched_result}"
                )
            ])

            if response["parsed"] is None or not response["parsed"].listings:

                data = javascript_request_api(url)
                response = llm.with_structured_output(
                    FoundListings,
                    method="json_schema",
                    include_raw=True
                ).invoke([
                    HumanMessage(
                        content=f"""
                        Extract and map the business listings from the following
                        API response into the provided structured output schema.

                        Include every business listing.
                        Do not invent information.
                        Use null for unavailable optional fields.

                        API response:
                        {json.dumps(data["listings"], ensure_ascii=False)}
                        """
                    )
                ])

            # DEBUG OUTPUT
            print("\n========== CLAUDE DEBUG ==========")

            print("\n1. PARSED RESPONSE:")
            print(response["parsed"])

            print("\n2. PARSING ERROR:")
            print(response["parsing_error"])

            raw = response["raw"]

            print("\n3. RAW CLAUDE RESPONSE:")
            print(raw.content)

            print("\n4. RESPONSE METADATA:")
            print(raw.response_metadata)

            print("\n5. TOOL CALLS:")
            print(getattr(raw, "tool_calls", []))

            print("==================================\n")

            if response is None:
                raise ValueError("Claude returned no listings response")

            if response["parsed"] is None:
                # Structured output failed
                print("Claude could not produce valid listing JSON.")

                print("Parsing error:")
                print(response["parsing_error"])

                print("Claude's raw response:")
                print(response["raw"].content)

                raise ValueError("Claude failed to return valid listing JSON")

            # Validate and convert to standard Python data.
            validated = FoundListings.model_validate(response["parsed"])
            listings = validated.model_dump(mode="json")["listings"]
            print(f"Successfully extracted {len(listings)} listings")
            valid_listings.extend(listings)


    except Exception as exc:
        log_event(
            run_id,
            "scrape",
            "extraction_failed",
            error=str(exc)
        )
        raise RuntimeError(
            "Business listing extraction failed"
        ) from exc

    # Write a snapshot.
    output_path = config.DEFAULT_LISTINGS
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as file:
        json.dump(
            valid_listings,
            file,
            indent=4,
            ensure_ascii=False
        )

    log_event(
        run_id,
        "scrape",
        "completed",
        count=len(valid_listings),
        output_file=str(output_path)
    )

    # Pass listings directly to the next node.
    return {
        "input_listings": valid_listings,
        "listings_source": str(output_path)
    }
