import React, { useState, useEffect } from "react";
import "./ProductCard.css";

function ProductCard({ part }) {
  const {
    part_number: partNumber,
    name,
    brand,
    appliance_type: applianceType,
    oem_part_number: oemPartNumber,
    replaces,
    price,
    availability,
    rating,
    review_count: reviewCount,
    image_url: imageUrl,
    partselect_url: url,
    install_difficulty: installDifficulty,
    install_time: installTime,
    install_video_url: installVideoUrl,
    fits_model: fitsModel,
  } = part;

  // Hide the image slot entirely if the URL fails to load — the card
  // degrades to the text-only layout. Reset when the URL changes (e.g. a
  // retried turn re-renders this slot with a fresh card).
  const [imageBroken, setImageBroken] = useState(false);
  useEffect(() => setImageBroken(false), [imageUrl]);

  const link =
    url || `https://www.partselect.com/PartSearchResult.aspx?SearchTerm=${partNumber}`;

  const inStock = availability && /in stock/i.test(availability);

  return (
    <div className="product-card">
      {imageUrl && !imageBroken && (
        <img
          className="product-card-image"
          src={imageUrl}
          alt={name}
          loading="lazy"
          onError={() => setImageBroken(true)}
        />
      )}
      <div className="product-card-body">
        <div className="product-card-title">{name}</div>
        <div className="product-card-meta">
          {brand && <span className="product-card-brand">{brand}</span>}
          {applianceType && applianceType !== "other" && (
            <span className="product-card-appliance">{applianceType}</span>
          )}
        </div>
        {rating != null && (
          <div className="product-card-rating">
            <span className="product-card-rating-star">★</span> {rating}
            {reviewCount != null && (
              <span className="product-card-rating-count">
                {" "}
                · {reviewCount} review{reviewCount === 1 ? "" : "s"}
              </span>
            )}
          </div>
        )}
        <div className="product-card-numbers">
          <span>
            PartSelect #: <strong>{partNumber}</strong>
          </span>
          {oemPartNumber && (
            <span>
              Mfr #:{" "}
              <a
                href={`https://www.partselect.com/PartSearchResult.aspx?SearchTerm=${encodeURIComponent(
                  oemPartNumber
                )}`}
                target="_blank"
                rel="noopener noreferrer"
              >
                {oemPartNumber}
              </a>
            </span>
          )}
          {replaces && (
            <span className="product-card-replaces">Replaces: {replaces}</span>
          )}
        </div>
        {(installDifficulty || installTime) && (
          <div className="product-card-difficulty">
            Install: {[installDifficulty, installTime].filter(Boolean).join(" · ")}
          </div>
        )}
        {fitsModel && (
          <div className="product-card-fits">Fits model {fitsModel}</div>
        )}
        {installVideoUrl && (
          <a
            className="product-card-video"
            href={installVideoUrl}
            target="_blank"
            rel="noopener noreferrer"
          >
            ▶ Install video
          </a>
        )}
      </div>
      <div className="product-card-footer">
        <div className="product-card-price-group">
          {price && <span className="product-card-price">{price}</span>}
          {availability && (
            <span
              className={`product-card-stock${
                inStock ? " product-card-stock-in" : ""
              }`}
            >
              {availability}
            </span>
          )}
        </div>
        <a
          className="product-card-link"
          href={link}
          target="_blank"
          rel="noopener noreferrer"
        >
          View on PartSelect
        </a>
      </div>
    </div>
  );
}

export default ProductCard;
