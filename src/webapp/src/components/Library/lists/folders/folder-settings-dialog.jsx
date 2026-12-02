import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Button,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControlLabel,
  FormGroup,
  FormHelperText,
  Switch,
} from '@mui/material';

import request from '../../../../utils/request';

// Same options as folder.conf in Version 2
export const FOLDER_OPTIONS = ['resume', 'shuffle', 'loop', 'single'];

const FolderSettingsDialog = ({
  folder,
  onClose,
  open,
}) => {
  const { t } = useTranslation();
  const [options, setOptions] = useState(null);
  const [hasError, setHasError] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (!open) return undefined;
    let isCurrent = true;
    setOptions(null);
    setHasError(false);
    (async () => {
      const { result, error } = await request('getFolderSettings', { folder });
      if (!isCurrent) return;
      if (error || !result) setHasError(true);
      else setOptions(result);
    })();
    return () => {
      isCurrent = false;
    };
  }, [folder, open]);

  const changeOption = async (option, value) => {
    setIsSaving(true);
    setHasError(false);
    const { result, error } = await request('setFolderSettings', { folder, [option]: value });
    setIsSaving(false);
    if (error || !result) setHasError(true);
    else setOptions(result);
  };

  return (
    <Dialog fullWidth maxWidth="xs" onClose={onClose} open={open}>
      <DialogTitle sx={{ overflowWrap: 'anywhere' }}>
        {t('library.folders.settings.title', { folder })}
      </DialogTitle>
      <DialogContent>
        {hasError &&
          <Alert severity="error" sx={{ marginBottom: 2 }}>
            {t('library.folders.settings.error')}
          </Alert>
        }
        {!options && !hasError && <CircularProgress />}
        {options &&
          <FormGroup>
            {FOLDER_OPTIONS.map((option) => (
              <div key={option}>
                <FormControlLabel
                  control={
                    <Switch
                      checked={Boolean(options[option])}
                      disabled={isSaving}
                      onChange={(event) => changeOption(option, event.target.checked)}
                    />
                  }
                  label={t(`library.folders.settings.${option}`)}
                  sx={{ minHeight: 44 }}
                />
                <FormHelperText sx={{ marginTop: 0, marginBottom: 1 }}>
                  {t(`library.folders.settings.${option}-help`)}
                </FormHelperText>
              </div>
            ))}
          </FormGroup>
        }
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} sx={{ minHeight: 44 }}>
          {t('general.buttons.close')}
        </Button>
      </DialogActions>
    </Dialog>
  );
};

export default FolderSettingsDialog;
