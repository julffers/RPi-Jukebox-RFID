import { useTranslation } from 'react-i18next';

import {
  Alert,
  Avatar,
  Button,
  Card,
  CardContent,
  CardHeader,
  Grid,
  Typography
} from '@mui/material';
import BookmarkIcon from '@mui/icons-material/Bookmark';

import Header from '../Header';
import ActionsControls from './controls/actions-controls';
import CardOptions from './controls/card-options';
import ControlsSelector from './controls/controls-selector';
import ManualCardId from './controls/manual-card-id';

const InfoNoCardSwiped = () => {
  const { t } = useTranslation();

  return (
    <Typography>
      {`⚠️ ${t('cards.form.no-card-swiped')}`}
    </Typography>
  );
};

const InfoUnsupportedAction = ({ func }) => {
  const { t } = useTranslation();

  return (
    <Typography sx={{ marginBottom: '20px' }}>
      {`ℹ️ ${t('cards.edit.unsupported-action', { func })}`}
    </Typography>
  );
};

const CardsForm = ({
  title,
  cardId,
  actionData,
  setActionData,
  cardOptions,
  setCardOptions,
  existingCard,
  onCardIdChange,
}) => {
  const { t } = useTranslation();

  return (
    <>
      <Header title={title} backLink="/cards" />
      <Grid container size={12}>
        <Grid size={12}>
          <Card elevation={0}>
            <CardHeader
              avatar={
                <Avatar aria-label={t('cards.form.no-card-swiped')}>
                  <BookmarkIcon />
                </Avatar>
              }
              title={
                cardId
                  ? cardId
                  : t('cards.form.no-card-id')
              }
              action={
                cardId && onCardIdChange &&
                  <Button size="small" onClick={() => onCardIdChange(undefined)}>
                    {t('cards.form.other-card')}
                  </Button>
              }
            />
            <CardContent>
              {cardId &&
                <>
                  {existingCard &&
                    <Alert severity="info" sx={{ marginBottom: '20px' }}>
                      {t('cards.form.already-registered', { func: existingCard.func })}
                    </Alert>
                  }
                  {actionData.unsupported &&
                    <InfoUnsupportedAction func={actionData.unsupported} />
                  }
                  <Grid container sx={{ alignItems: 'center' }}>
                    <ControlsSelector
                      actionData={actionData}
                      setActionData={setActionData}
                      cardId={cardId}
                    />
                  </Grid>
                  <CardOptions
                    cardOptions={cardOptions}
                    setCardOptions={setCardOptions}
                  />
                  <ActionsControls
                    actionData={actionData}
                    cardId={cardId}
                    cardOptions={cardOptions}
                  />
                </>
              }
              {!cardId &&
                <>
                  <InfoNoCardSwiped />
                  {onCardIdChange && <ManualCardId onSubmit={onCardIdChange} />}
                </>
              }
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </>
  );
};



export default CardsForm;
