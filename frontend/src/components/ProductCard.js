import React from "react";
import "./ProductCard.css";

function ProductCard({ part }) {
  const {
    part_number: partNumber,
    name,
    brand,
    appliance_type: applianceType,
    oem_part_number: oemPartNumber,
    price,
    partselect_url: url,
    install_difficulty: installDifficulty,
  } = part;

  const link =
    url || `https://www.partselect.com/PartSearchResult.aspx?SearchTerm=${partNumber}`;

  return (
    <div className="product-card">
      <div className="product-card-body">
        <div className="product-card-title">{name}</div>
        <div className="product-card-meta">
          {brand && <span className="product-card-brand">{brand}</span>}
          {applianceType && applianceType !== "other" && (
            <span className="product-card-appliance">{applianceType}</span>
          )}
        </div>
        <div className="product-card-numbers">
          <span>
            PartSelect #: <strong>{partNumber}</strong>
          </span>
          {oemPartNumber && <span>Mfr #: {oemPartNumber}</span>}
        </div>
        {installDifficulty && (
          <div className="product-card-difficulty">
            Install: {installDifficulty}
          </div>
        )}
      </div>
      <div className="product-card-footer">
        {price && <span className="product-card-price">{price}</span>}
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
