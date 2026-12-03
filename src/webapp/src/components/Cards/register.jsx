import { useContext, useEffect, useRef, useState } from 'react';
import { omit } from 'ramda';
import { useTranslation } from 'react-i18next';

import PubSubContext from '../../context/pubsub/context';
import request from '../../utils/request';
import CardsForm from './form';
import { useLocation } from 'react-router-dom';

const CardsRegister = () => {
  const { t } = useTranslation();
  const {
    state: { 'rfid.card_id': swipedCardId },
    setState
  } = useContext(PubSubContext);
  const { state: locationState } = useLocation();
  const { registerCard } = locationState || {};

  const [cardId, setCardId] = useState(registerCard?.cardId);
  const [actionData, setActionData] = useState(registerCard?.actionData || {});
  const [cardOptions, setCardOptions] = useState({});
  const [registeredCards, setRegisteredCards] = useState({});
  // A card swiped before this page was opened must not be taken over
  const staleSwipe = useRef(swipedCardId);

  useEffect(() => {
    setState(state => (omit(['rfid.card_id'], state)));
  }, [setState]);

  useEffect(() => {
    if (!swipedCardId) {
      staleSwipe.current = undefined;
    } else if (swipedCardId !== staleSwipe.current) {
      setCardId(swipedCardId);
    }
  }, [swipedCardId]);

  useEffect(() => {
    let isCurrent = true;
    request('cardsList').then(({ result }) => {
      if (isCurrent && result) setRegisteredCards(result);
    });
    return () => {
      isCurrent = false;
    };
  }, []);

  const handleCardIdChange = (newCardId) => {
    // Forget the swiped card, so swiping it again selects it again
    setState(state => (omit(['rfid.card_id'], state)));
    setCardId(newCardId);
  };

  return (
    <CardsForm
      title={t('cards.register.register-card')}
      cardId={cardId}
      actionData={actionData}
      setActionData={setActionData}
      cardOptions={cardOptions}
      setCardOptions={setCardOptions}
      existingCard={cardId ? registeredCards[cardId] : undefined}
      onCardIdChange={handleCardIdChange}
    />
  );
};

export default CardsRegister;
