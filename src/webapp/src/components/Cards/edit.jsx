import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';

import request from '../../utils/request';
import CardsForm from './form';
import { pickCardOptions } from './controls/card-options';
import {
  buildActionData,
  findActionByCommand,
} from './utils';

const CardsEdit = () => {
  const { t } = useTranslation();
  const { cardId } = useParams();
  const [actionData, setActionData] = useState({});
  const [cardOptions, setCardOptions] = useState({});

  useEffect(() => {
    const loadCardList = async () => {
      if (cardId) {
        const { result, error } = await request('cardsList');

        if (result && result[cardId]) {
          const {
            action: { args },
            from_alias: command,
            func,
          } = result[cardId];

          const action = command && findActionByCommand(command);

          // Cards with an action the Web App cannot edit (no alias, or an alias not
          // offered here) keep their action until the user picks a new one.
          setActionData(
            action
              ? buildActionData(action, command, args)
              : { unsupported: func || command || '?' }
          );
          setCardOptions(pickCardOptions(result[cardId]));
        }

        if (error) {
          console.error(error);
        }
      }
    }

    loadCardList();
  }, [cardId]);

  return (
    <CardsForm
      title={t('cards.edit.edit-card')}
      cardId={cardId}
      actionData={actionData}
      setActionData={setActionData}
      cardOptions={cardOptions}
      setCardOptions={setCardOptions}
    />
  );
};

export default CardsEdit;
