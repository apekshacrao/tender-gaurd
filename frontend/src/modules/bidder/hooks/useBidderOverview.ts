// Owner: Vishal | Module: Bidder
import { useCallback, useEffect, useState } from "react";
import type {
  BidderAwardDTO,
  BidderParticipationDTO,
  BidderSummaryDTO,
  RelationshipIntelligenceDTO,
} from "../../../shared/types/contracts";
import { bidderService } from "../services/bidderService";

export function useBidderOverview() {
  const [searchQuery, setSearchQuery] = useState("");
  const [minAwards, setMinAwards] = useState(5);
  const [bidders, setBidders] = useState<BidderSummaryDTO[]>([]);
  const [selectedBidder, setSelectedBidder] = useState<BidderSummaryDTO | null>(null);
  const [relationships, setRelationships] = useState<RelationshipIntelligenceDTO | null>(null);
  const [participations, setParticipations] = useState<BidderParticipationDTO[]>([]);
  const [awards, setAwards] = useState<BidderAwardDTO[]>([]);
  const [awardsUnavailableNote, setAwardsUnavailableNote] = useState<string | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadList = useCallback(() => {
    setLoadingList(true);
    setError(null);
    bidderService
      .listAnalyticalBidders({ q: searchQuery, minAwards, pageSize: 15 })
      .then((res) => {
        const clean = res.items.filter(
          (b) => b.bidder_display_name && !/^[-.\s]+$/.test(b.bidder_display_name)
        );
        const list = clean.length > 0 ? clean : res.items;
        setBidders(list);
        if (list.length > 0) {
          const preferred =
            list.find((x) => x.bidder_display_name?.toUpperCase().includes("PYROTECH")) ??
            list.find((x) => x.resolution_status === "needs_review") ??
            list[0];
          setSelectedBidder((prev) =>
            prev && list.some((x) => x.bidder_id === prev.bidder_id) ? prev : preferred
          );
        } else {
          setSelectedBidder(null);
        }
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoadingList(false));
  }, [searchQuery, minAwards]);

  useEffect(() => {
    loadList();
  }, [loadList]);

  useEffect(() => {
    if (!selectedBidder) {
      setRelationships(null);
      setParticipations([]);
      setAwards([]);
      setAwardsUnavailableNote(null);
      return;
    }
    setLoadingDetail(true);
    setAwardsUnavailableNote(null);
    let cancelled = false;

    bidderService.getDatasetAvailability().then((avail) => {
      if (cancelled) return;
      Promise.allSettled([
        bidderService.getRelationships(selectedBidder.bidder_id),
        avail.participations
          ? bidderService.getParticipations(selectedBidder.bidder_id)
          : Promise.resolve({ items: [], total: 0, page: 1, page_size: 15 }),
        avail.awards
          ? bidderService.getAwards(selectedBidder.bidder_id)
          : Promise.reject(new Error("Award records dataset is not loaded in this environment.")),
      ])
        .then(([relRes, partRes, awardRes]) => {
          if (cancelled) return;
          setRelationships(relRes.status === "fulfilled" ? relRes.value : null);
          setParticipations(partRes.status === "fulfilled" ? partRes.value.items : []);
          if (awardRes.status === "fulfilled") {
            setAwards(awardRes.value.items);
          } else {
            setAwards([]);
            setAwardsUnavailableNote(
              awardRes.reason instanceof Error
                ? awardRes.reason.message
                : "Award records dataset is not available."
            );
          }
        })
        .finally(() => {
          if (!cancelled) setLoadingDetail(false);
        });
    });

    return () => {
      cancelled = true;
    };
  }, [selectedBidder]);

  const selectById = useCallback(
    (bidderId: string) => {
      const existing = bidders.find((b) => b.bidder_id === bidderId);
      if (existing) {
        setSelectedBidder(existing);
        return;
      }
      setSearchQuery(bidderId);
    },
    [bidders]
  );

  return {
    searchQuery,
    setSearchQuery,
    minAwards,
    setMinAwards,
    bidders,
    selectedBidder,
    setSelectedBidder,
    selectById,
    relationships,
    participations,
    awards,
    awardsUnavailableNote,
    loadingList,
    loadingDetail,
    error,
    reload: loadList,
  };
}
